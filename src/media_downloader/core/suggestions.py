import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Set

_HANDLE_RE = re.compile(r"@([A-Za-z0-9._]{1,30})")
_NAME_HANDLE_SUFFIX_RE = re.compile(r"^\s*(.+?)\s+@([A-Za-z0-9._]{1,30})\s*$")

_PHOTOGRAPHER_KEYWORDS = (
    "photographer",
    "photography",
    "photog",
    "photo studio",
    "portrait",
    "film",
    "camera",
    "lens",
    "visuals",
    "captured",
    "攝影",
    "摄影",
    "約拍",
    "约拍",
    "人像",
    "寫真",
    "写真",
    "カメラマン",
    "撮影",
    "作品集",
)

_PHOTOGRAPHER_EMOJIS = ("📷", "📸")

_PHOTOGRAPHER_CREDIT_RE = re.compile(
    r"(?:photo(?:graphy|grapher|s)?|shot|pic|camera|credit|cr|ph|攝影|摄影|拍攝|拍摄|撮影|📷|📸)\s*(?:by|:|：)?\s*@([A-Za-z0-9._]{1,30})",
    re.IGNORECASE,
)

_MODEL_CREDIT_RE = re.compile(
    r"(?:model|md|muse|talent|starring|feat\.?|ft\.?|with|出鏡|出镜|麻豆|模特|合作|人物|被攝|被摄|モデル)\s*(?:by|:|：)?\s*@([A-Za-z0-9._]{1,30})",
    re.IGNORECASE,
)

_INVALID_HANDLES = {"instagram", "instagram_user", "threads", "explore", "reels"}


def _is_valid_handle(handle: Optional[str]) -> bool:
    if not handle:
        return False
    h = handle.strip().lstrip("@")
    if not h or h.lower() in _INVALID_HANDLES:
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9._]{1,30}", h))


def is_photographer_account(handle: str, bio: str = "") -> bool:
    """Return True if the handle or bio strongly indicates a photographer/studio account."""
    h_lower = (handle or "").lower()
    b_lower = (bio or "").lower()
    combined = f"{h_lower} {b_lower}"

    if any(kw in combined for kw in _PHOTOGRAPHER_KEYWORDS):
        return True
    if any(em in (bio or "") for em in _PHOTOGRAPHER_EMOJIS):
        return True
    if any(tok in h_lower for tok in ("photo", "studio", "film", "snap", "cam")):
        return True
    return False


def build_suffix_history_map(
    metadata_list: List[Dict[str, Any]],
    sheet_rows: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Build lookup maps from past renames and saved profile full names."""
    suffix_counts: Dict[str, Counter] = defaultdict(Counter)
    handle_to_name: Dict[str, str] = {}

    def _ingest_suffix(raw_suffix: str):
        s = (raw_suffix or "").strip()
        if not s:
            return
        m_full = _NAME_HANDLE_SUFFIX_RE.match(s)
        if m_full:
            name = m_full.group(1).strip()
            handle = m_full.group(2).strip()
            if _is_valid_handle(handle) and name and name.lower() != handle.lower():
                h_key = handle.lower()
                suffix_counts[h_key][f"{name} @{handle}"] += 3
                handle_to_name.setdefault(h_key, name)
            return

        m_bare = re.fullmatch(r"@([A-Za-z0-9._]{1,30})", s)
        if m_bare:
            handle = m_bare.group(1).strip()
            if _is_valid_handle(handle):
                suffix_counts[handle.lower()][f"@{handle}"] += 1

    for meta in metadata_list or []:
        if not isinstance(meta, dict):
            continue
        _ingest_suffix(meta.get("suffix") or "")

        owner = (meta.get("owner_username") or "").strip()
        owner_fn = (meta.get("owner_full_name") or "").strip()
        if _is_valid_handle(owner) and owner_fn and owner_fn.lower() != owner.lower():
            handle_to_name.setdefault(owner.lower(), owner_fn)

        for h, fn in (meta.get("profile_full_names") or {}).items():
            if _is_valid_handle(h) and fn and str(fn).strip().lower() != h.lower():
                handle_to_name.setdefault(h.lower(), str(fn).strip())

    for row in sheet_rows or []:
        if isinstance(row, dict):
            _ingest_suffix(row.get("suffix") or "")

    handle_to_suffix: Dict[str, str] = {}
    for h_key, counter in suffix_counts.items():
        if counter:
            handle_to_suffix[h_key] = counter.most_common(1)[0][0]

    return {
        "handle_to_suffix": handle_to_suffix,
        "handle_to_name": handle_to_name,
    }


def suggest_person_suffixes(
    post: Dict[str, Any],
    history_maps: Optional[Dict[str, Dict[str, Any]]] = None,
    max_suggestions: int = 5,
) -> List[str]:
    """Suggest 'Name @handle' (or '@handle') candidates for a post.

    Handles posts published by photographers by prioritizing explicit model/subject
    credits, tagged users, and caption @mentions over the photographer's handle.
    Returns [] if no valid candidates are found.
    """
    history_maps = history_maps or {}
    handle_to_suffix: Dict[str, str] = history_maps.get("handle_to_suffix") or {}
    handle_to_name: Dict[str, str] = history_maps.get("handle_to_name") or {}

    meta = post.get("metadata") or {}
    owner = (post.get("username") or meta.get("owner_username") or "").strip().lstrip("@")
    bio = (post.get("profile_bio") or meta.get("profile_bio") or "").strip()
    caption = (post.get("caption") or meta.get("caption") or "").strip()
    profile_usernames = list(post.get("profile_usernames") or meta.get("profile_usernames") or [])
    tagged_users = list(meta.get("tagged_users") or [])

    local_full_names: Dict[str, str] = {}
    for h, fn in (meta.get("profile_full_names") or {}).items():
        if _is_valid_handle(h) and fn:
            local_full_names[h.lower()] = str(fn).strip()
    owner_fn = (meta.get("owner_full_name") or "").strip()
    if _is_valid_handle(owner) and owner_fn:
        local_full_names.setdefault(owner.lower(), owner_fn)

    photographer_handles: Set[str] = set()
    for m in _PHOTOGRAPHER_CREDIT_RE.finditer(caption):
        h = m.group(1).strip()
        if _is_valid_handle(h):
            photographer_handles.add(h.lower())

    model_handles: List[str] = []
    for m in _MODEL_CREDIT_RE.finditer(caption):
        h = m.group(1).strip()
        if _is_valid_handle(h) and h.lower() not in photographer_handles:
            model_handles.append(h)

    caption_mentions: List[str] = []
    for m in _HANDLE_RE.finditer(caption):
        h = m.group(1).strip()
        if _is_valid_handle(h):
            caption_mentions.append(h)

    owner_is_photographer = is_photographer_account(owner, bio) or (
        _is_valid_handle(owner) and owner.lower() in photographer_handles
    )

    ordered_candidates: List[str] = []

    def _add_candidate(h: str):
        clean_h = (h or "").strip().lstrip("@")
        if not _is_valid_handle(clean_h):
            return
        if not any(existing.lower() == clean_h.lower() for existing in ordered_candidates):
            ordered_candidates.append(clean_h)

    for h in model_handles:
        _add_candidate(h)

    for h in tagged_users:
        if h.strip().lstrip("@").lower() not in photographer_handles:
            _add_candidate(h)

    if owner_is_photographer:
        for h in caption_mentions:
            h_low = h.lower()
            if h_low not in photographer_handles and h_low != owner.lower():
                _add_candidate(h)
        for h in profile_usernames:
            h_low = (h or "").strip().lstrip("@").lower()
            if h_low not in photographer_handles and h_low != owner.lower():
                _add_candidate(h)
        if not ordered_candidates and _is_valid_handle(owner):
            _add_candidate(owner)
    else:
        for h in profile_usernames:
            if (h or "").strip().lstrip("@").lower() not in photographer_handles:
                _add_candidate(h)
        if _is_valid_handle(owner) and owner.lower() not in photographer_handles:
            _add_candidate(owner)
        for h in caption_mentions:
            if h.lower() not in photographer_handles:
                _add_candidate(h)

    suggestions: List[str] = []
    for handle in ordered_candidates:
        h_low = handle.lower()
        name = local_full_names.get(h_low) or handle_to_name.get(h_low) or ""
        if name and name.lower() != h_low:
            formatted = f"{name} @{handle}"
        elif h_low in handle_to_suffix:
            formatted = handle_to_suffix[h_low]
        else:
            formatted = f"@{handle}"

        if formatted not in suggestions:
            suggestions.append(formatted)
        if len(suggestions) >= max_suggestions:
            break

    return suggestions
