document.addEventListener("DOMContentLoaded", () => {
    // DOM Elements
    const syncBtn = document.getElementById("sync-btn");
    const convertToJpegCheckbox = document.getElementById("convert-to-jpeg");
    const statusCard = document.getElementById("status-card");
    const statusTitle = document.getElementById("status-title");
    const statusSpinner = document.getElementById("status-spinner");
    const progressBar = document.getElementById("progress-bar");
    const statusMessage = document.getElementById("status-message");
    const postsGallery = document.getElementById("posts-gallery");
    const noPosts = document.getElementById("no-posts");
    const noPostsText = document.getElementById("no-posts-text");
    const postsCount = document.getElementById("posts-count");
    const countTotal = document.getElementById("count-total");
    const countDownloaded = document.getElementById("count-downloaded");
    const countRenamed = document.getElementById("count-renamed");
    const countS3 = document.getElementById("count-s3");
    const countPending = document.getElementById("count-pending");

    const lightbox = document.getElementById("media-lightbox");
    const lightboxBody = document.getElementById("lightbox-body");
    const lightboxClose = document.getElementById("lightbox-close");
    const lightboxBackdrop = lightbox ? lightbox.querySelector(".media-lightbox-backdrop") : null;

    let allPosts = [];

    function closeLightbox() {
        if (!lightbox) return;
        lightbox.style.display = "none";
        if (lightboxBody) lightboxBody.innerHTML = "";
    }

    function openLightbox(url, type, filename) {
        if (!lightbox || !lightboxBody) return;
        if (type === "video") {
            lightboxBody.innerHTML = `<video src="${escapeHTML(url)}" controls autoplay playsinline class="lightbox-media"></video>`;
        } else {
            lightboxBody.innerHTML = `<img src="${escapeHTML(url)}" alt="${escapeHTML(filename || "Media preview")}" class="lightbox-media">`;
        }
        lightbox.style.display = "flex";
    }

    if (lightboxClose) lightboxClose.addEventListener("click", closeLightbox);
    if (lightboxBackdrop) lightboxBackdrop.addEventListener("click", closeLightbox);
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") closeLightbox();
    });

    function updateStatusCounts(posts) {
        const counts = { PENDING: 0, S3: 0, RENAMED: 0, DOWNLOADED: 0 };
        (posts || []).forEach(p => {
            const st = (p.status || "PENDING").toUpperCase().trim();
            if (counts[st] !== undefined) {
                counts[st]++;
            } else {
                counts.PENDING++;
            }
        });
        const total = (posts || []).length;
        if (countTotal) countTotal.textContent = total;
        if (countDownloaded) countDownloaded.textContent = counts.DOWNLOADED;
        if (countRenamed) countRenamed.textContent = counts.RENAMED;
        if (countS3) countS3.textContent = counts.S3;
        if (countPending) countPending.textContent = counts.PENDING;
        if (postsCount) postsCount.textContent = `${total} items`;
    }

    function formatTimeNY(dtStr) {
        if (!dtStr || !String(dtStr).trim()) return "";
        const raw = String(dtStr).trim();
        if (raw.endsWith(" EST") || raw.endsWith(" EDT")) {
            return raw;
        }
        try {
            let candidate = raw;
            if (!/[zZ]|[+-]\d{2}:?\d{2}$/.test(candidate)) {
                candidate = candidate.replace(" ", "T") + "Z";
            }
            const date = new Date(candidate);
            if (isNaN(date.getTime())) return raw;
            const parts = new Intl.DateTimeFormat("en-US", {
                timeZone: "America/New_York",
                year: "numeric",
                month: "2-digit",
                day: "2-digit",
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
                hour12: false,
                timeZoneName: "short",
            }).formatToParts(date);
            const map = {};
            parts.forEach(p => { map[p.type] = p.value; });
            const hour = map.hour === "24" ? "00" : map.hour;
            return `${map.year}-${map.month}-${map.day} ${hour}:${map.minute}:${map.second} ${map.timeZoneName || "ET"}`;
        } catch (e) {
            return raw;
        }
    }

    // ── Auto Load on Page Init ────────────────────────────────────
    async function loadInitialPosts() {
        try {
            const res = await fetch("/api/spreadsheet/posts?include_suggestions=true");
            const data = await res.json();
            if (res.ok && data.success && data.posts && data.posts.length > 0) {
                allPosts = data.posts;
                renderGallery(allPosts);
            }
        } catch (e) {
            console.log("Initial posts load skipped/failed", e);
        }
    }
    loadInitialPosts();

    // ── Sync ──────────────────────────────────────────────────────
    syncBtn.addEventListener("click", async () => {
        statusCard.style.display = "flex";
        statusTitle.textContent = "Syncing from Google Sheet...";
        statusSpinner.style.display = "block";
        progressBar.style.width = "25%";
        progressBar.style.background = "var(--primary-glow)";
        statusMessage.textContent = "Reading spreadsheet data and processing pending posts...";
        syncBtn.disabled = true;

        try {
            const convertToJpeg = convertToJpegCheckbox ? convertToJpegCheckbox.checked : true;
            const res = await fetch(
                `/api/spreadsheet/sync?include_suggestions=true&convert_to_jpeg=${convertToJpeg}`,
                { method: "POST" }
            );
            const data = await res.json();

            if (res.ok && data.success) {
                statusTitle.textContent = "Sync Complete";
                statusSpinner.style.display = "none";
                progressBar.style.width = "100%";
                progressBar.style.background = "var(--success-color)";
                const counts = [
                    data.pending_count > 0 ? `${data.pending_count} pending` : null,
                    data.s3_count > 0 ? `${data.s3_count} on S3` : null,
                    data.renamed_count > 0 ? `${data.renamed_count} renamed` : null,
                    data.downloaded_count > 0 ? `${data.downloaded_count} downloaded` : null,
                ].filter(Boolean).join(", ");
                statusMessage.textContent = `Loaded ${data.posts.length} posts. ${counts || "No posts yet."}`;

                allPosts = data.posts;
                renderGallery(allPosts);

                setTimeout(() => { statusCard.style.display = "none"; }, 3500);
            } else {
                showError("Sync failed: " + (data.detail || "Unknown error"));
            }
        } catch (err) {
            showError("Network error while syncing.");
        } finally {
            syncBtn.disabled = false;
        }
    });

    // ── Thumbnails Builder (All Pics & Videos) ────────────────────
    function buildThumbnailsHtml(post) {
        const meta = post.metadata || {};
        const identifier = post.identifier || meta.shortcode || meta.post_id || "";
        const platform = post.platform || "instagram";

        let mediaItems = Array.isArray(post.media_items) ? post.media_items : [];
        if (mediaItems.length === 0 && Array.isArray(meta.media_files) && meta.media_files.length > 0 && identifier) {
            mediaItems = meta.media_files.map(fname => {
                const low = fname.toLowerCase();
                const isVid = low.endsWith(".mp4") || low.endsWith(".mov") || low.endsWith(".webm");
                return {
                    filename: fname,
                    url: `/downloads/${platform}/${identifier}/${fname}`,
                    type: isVid ? "video" : "image",
                };
            });
        }
        if (mediaItems.length === 0 && post.thumbnail_url) {
            mediaItems = [{ filename: "thumbnail", url: post.thumbnail_url, type: "image" }];
        }

        if (mediaItems.length === 0) {
            return `
                <div class="thumbnail-placeholder">
                    <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="1.5">
                        <rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect>
                        <circle cx="8.5" cy="8.5" r="1.5"></circle>
                        <polyline points="21 15 16 10 5 21"></polyline>
                    </svg>
                </div>
            `;
        }

        const isSingle = mediaItems.length === 1;
        const tilesHtml = mediaItems.map((item, idx) => {
            const url = item.url || "";
            const isVideo = item.type === "video";
            const mediaEl = isVideo
                ? `<video src="${escapeHTML(url)}#t=0.1" muted preload="metadata" playsinline></video>
                   <span class="media-video-badge" title="Video">▶</span>`
                : `<img src="${escapeHTML(url)}" alt="Post media ${idx + 1}" loading="lazy">`;
            return `
                <button type="button" class="media-thumb-tile" data-url="${escapeHTML(url)}" data-type="${escapeHTML(item.type)}" data-filename="${escapeHTML(item.filename || "")}" title="Click to preview">
                    ${mediaEl}
                </button>
            `;
        }).join("");

        const countBadge = mediaItems.length > 1
            ? `<span class="media-count-badge">${mediaItems.length}</span>`
            : "";

        return `
            <div class="card-media-grid ${isSingle ? "card-media-single" : "card-media-multi"}">
                ${tilesHtml}
            </div>
            ${countBadge}
        `;
    }

    // ── Action Builders ───────────────────────────────────────────
    function buildActiveActionsHtml(post) {
        const meta = post.metadata || {};
        const currentSuffix = post.suffix || meta.suffix || "";
        const suggestions = Array.isArray(post.suggestions) ? post.suggestions : [];

        let suggestionsHtml = "";
        if (suggestions.length > 0) {
            const pills = suggestions.map(s => `
                <button type="button" class="suggestion-pill" data-suggestion="${escapeHTML(s)}" title="Use suggestion: ${escapeHTML(s)}">
                    ${escapeHTML(s)}
                </button>
            `).join("");
            suggestionsHtml = `<div class="suffix-suggestions">${pills}</div>`;
        }

        return `
            <div class="card-action-group">
                <div class="card-action-row">
                    <input type="text" class="rename-suffix-input" placeholder="Suffix (e.g. 元元 @1105ya)" value="${escapeHTML(currentSuffix)}" data-url="${escapeHTML(post.link)}">
                    <button type="button" class="card-btn card-btn-rename btn-rename-post" data-url="${escapeHTML(post.link)}">
                        <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                            <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
                        </svg>
                        <span>Rename</span>
                    </button>
                </div>
                ${suggestionsHtml}
            </div>
            <button type="button" class="card-btn card-btn-download btn-mark-downloaded" data-url="${escapeHTML(post.link)}" title="Mark as DOWNLOADED without downloading files">
                <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                    <polyline points="20 6 9 17 4 12"></polyline>
                </svg>
                <span>Download</span>
            </button>
        `;
    }

    function buildDownloadedActionsHtml(url, identifier, suffix) {
        let html = "";
        if (suffix) {
            html += `
                <div class="card-action-row">
                    <input type="text" class="rename-suffix-input suffix-readonly" value="${escapeHTML(suffix)}" readonly title="Suffix: ${escapeHTML(suffix)}">
                    <button type="button" class="card-btn card-btn-copy btn-copy-suffix" data-suffix="${escapeHTML(suffix)}">
                        <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                            <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
                            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
                        </svg>
                        <span>Copy</span>
                    </button>
                </div>
            `;
        }
        html += `
            <button type="button" class="card-btn card-btn-folder btn-open-card-folder" data-identifier="${escapeHTML(identifier)}">
                <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>
                </svg>
                <span>Open Folder</span>
            </button>
            <button type="button" class="card-btn card-btn-revert btn-revert-downloaded" data-url="${escapeHTML(url)}" title="Revert DOWNLOADED status">
                <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                    <polyline points="1 4 1 10 7 10"></polyline>
                    <path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"></path>
                </svg>
                <span>Revert</span>
            </button>
        `;
        return html;
    }

    // ── Render Gallery ───────────────────────────────────────────
    function renderGallery(posts) {
        updateStatusCounts(posts);

        const existingCards = postsGallery.querySelectorAll(".spreadsheet-post-card");
        existingCards.forEach(el => el.remove());

        if (posts.length === 0) {
            noPosts.style.display = "flex";
            noPostsText.textContent = "No posts found.";
            postsCount.textContent = "0 items";
            return;
        }

        noPosts.style.display = "none";
        postsCount.textContent = `${posts.length} items`;

        posts.forEach((post) => {
            const card = document.createElement("article");
            card.className = "spreadsheet-post-card";
            card.dataset.url = post.link;

            const meta = post.metadata || {};
            const identifier = post.identifier || meta.shortcode || meta.post_id || "";
            const platform = post.platform || "instagram";

            let username = post.username || meta.owner_username || "";
            if (!username || username === "instagram_user") {
                username = meta.owner_username || post.username || "instagram_user";
            }

            const platformLabel = platform === "instagram" ? "Instagram" : "Threads";

            let statusClass = "status-pending";
            if (post.status === "S3") statusClass = "status-s3";
            else if (post.status === "RENAMED") statusClass = "status-renamed";
            else if (post.status === "DOWNLOADED") statusClass = "status-downloaded";

            const thumbnailHtml = buildThumbnailsHtml(post);

            const bioText = post.profile_bio || meta.profile_bio || "";
            const bioHtml = bioText
                ? `<p class="card-profile-bio" title="${escapeHTML(bioText)}">${escapeHTML(bioText)}</p>`
                : "";

            const captionText = post.caption || meta.caption || "";
            const captionHtml = captionText
                ? `<p class="card-caption" title="${escapeHTML(captionText)}">${escapeHTML(captionText)}</p>`
                : `<p class="card-caption card-caption-empty">No caption</p>`;

            const usernamesList = (post.profile_usernames || meta.profile_usernames || []).filter(u => u && u !== "instagram_user");
            const orderedHandles = [];
            if (username && username !== "instagram_user") orderedHandles.push(username);
            usernamesList.forEach(u => {
                if (!orderedHandles.some(existing => existing.toLowerCase() === u.toLowerCase())) {
                    orderedHandles.push(u);
                }
            });
            if (orderedHandles.length === 0 && username) {
                orderedHandles.push(username);
            }

            const usernamesHtml = orderedHandles.map(u => {
                const uUrl = platform === "instagram"
                    ? `https://instagram.com/${u}`
                    : `https://www.threads.net/@${u}`;
                return `<a href="${uUrl}" target="_blank" rel="noopener" class="author-link">@${escapeHTML(u)}</a>`;
            }).join(", ");

            const currentSuffix = post.suffix || meta.suffix || "";
            card.dataset.suffix = currentSuffix;

            let actionsHtml = "";
            if (post.status === "S3" || post.status === "RENAMED") {
                actionsHtml = buildActiveActionsHtml(post);
            } else if (post.status === "DOWNLOADED") {
                actionsHtml = buildDownloadedActionsHtml(post.link, identifier, currentSuffix);
            }

            const folderName = identifier;
            const folderHtml = folderName ? `
                <span class="card-folder-badge" title="Folder name: ${escapeHTML(folderName)}">
                    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>
                    </svg>
                    ${escapeHTML(folderName)}
                </span>
            ` : "";

            const addedTimeNY = formatTimeNY(post.datetime);
            const datetimeHtml = addedTimeNY ? `
                <span class="card-datetime-badge" title="Added to spreadsheet (New York time): ${escapeHTML(addedTimeNY)}">
                    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                        <circle cx="12" cy="12" r="10"></circle>
                        <polyline points="12 6 12 12 16 14"></polyline>
                    </svg>
                    Added: ${escapeHTML(addedTimeNY)}
                </span>
            ` : "";

            const publishedTimeNY = formatTimeNY(post.published_at || meta.published_at || "");
            const publishedHtml = publishedTimeNY ? `
                <span class="card-published-badge" title="Post published date (New York time): ${escapeHTML(publishedTimeNY)}">
                    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect>
                        <line x1="16" y1="2" x2="16" y2="6"></line>
                        <line x1="8" y1="2" x2="8" y2="6"></line>
                        <line x1="3" y1="10" x2="21" y2="10"></line>
                    </svg>
                    Published: ${escapeHTML(publishedTimeNY)}
                </span>
            ` : "";

            card.innerHTML = `
                <div class="card-thumbnail card-thumbnail-multi">
                    ${thumbnailHtml}
                </div>
                <div class="card-details">
                    <div class="card-header-row">
                        <div class="card-usernames">${usernamesHtml}</div>
                        <div class="card-header-meta">
                            ${publishedHtml}
                            ${datetimeHtml}
                            ${folderHtml}
                            <span class="status-badge ${statusClass}">${escapeHTML(post.status)}</span>
                        </div>
                    </div>
                    ${bioHtml}
                    <a href="${escapeHTML(post.link)}" target="_blank" rel="noopener" class="card-post-link">
                        <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
                            <polyline points="15 3 21 3 21 9"></polyline>
                            <line x1="10" y1="14" x2="21" y2="3"></line>
                        </svg>
                        View on ${platformLabel}
                    </a>
                    ${captionHtml}
                    <div class="card-actions">
                        ${actionsHtml}
                    </div>
                </div>
            `;

            postsGallery.appendChild(card);
        });

        attachCardEventListeners(postsGallery);
    }

    // ── Individual Button Binders ─────────────────────────────────
    function bindMediaTiles(root) {
        root.querySelectorAll(".media-thumb-tile").forEach(tile => {
            tile.addEventListener("click", () => {
                openLightbox(tile.dataset.url, tile.dataset.type, tile.dataset.filename);
            });
        });
    }

    function bindSuggestionPills(root) {
        root.querySelectorAll(".suggestion-pill").forEach(pill => {
            pill.addEventListener("click", () => {
                const suggestion = pill.dataset.suggestion || "";
                const group = pill.closest(".card-action-group");
                const input = group ? group.querySelector(".rename-suffix-input") : null;
                if (input && suggestion) {
                    input.value = suggestion;
                    input.focus();
                }
            });
        });
    }

    function bindRenameButton(btn) {
        btn.addEventListener("click", async () => {
            const url = btn.dataset.url;
            const actionRow = btn.closest(".card-action-row");
            const suffixInput = actionRow ? actionRow.querySelector(".rename-suffix-input") : null;
            const suffix = suffixInput ? suffixInput.value.trim() : "";

            if (!suffix) {
                alert("Please enter a suffix.");
                return;
            }

            btn.disabled = true;
            const btnText = btn.querySelector("span");
            const originalText = btnText ? btnText.textContent : "Rename";
            if (btnText) btnText.textContent = "Renaming...";

            try {
                const res = await fetch("/api/spreadsheet/rename", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ url, suffix, from_original: true }),
                });
                const data = await res.json();
                if (res.ok && data.success) {
                    const card = btn.closest(".spreadsheet-post-card");
                    const matchedPost = allPosts.find(p => p.link === url || p.rectified_link === url);
                    if (matchedPost) {
                        matchedPost.status = "RENAMED";
                        matchedPost.suffix = data.suffix || suffix;
                        if (Array.isArray(data.media_items)) {
                            matchedPost.media_items = data.media_items;
                        }
                        if (data.thumbnail_url) {
                            matchedPost.thumbnail_url = data.thumbnail_url;
                        }
                    }
                    if (card) {
                        card.dataset.suffix = data.suffix || suffix;
                        const badge = card.querySelector(".status-badge");
                        if (badge) {
                            badge.className = "status-badge status-renamed";
                            badge.textContent = "RENAMED";
                        }
                        if (Array.isArray(data.media_items) && matchedPost) {
                            const thumbWrap = card.querySelector(".card-thumbnail");
                            if (thumbWrap) {
                                thumbWrap.innerHTML = buildThumbnailsHtml(matchedPost);
                                bindMediaTiles(thumbWrap);
                            }
                        }
                    }
                    updateStatusCounts(allPosts);
                    if (btnText) btnText.textContent = "Renamed ✓";
                    btn.style.background = "rgba(34, 197, 94, 0.25)";
                    btn.style.color = "rgb(74, 222, 128)";
                    setTimeout(() => {
                        btn.disabled = false;
                        if (btnText) btnText.textContent = originalText;
                        btn.style.background = "";
                        btn.style.color = "";
                    }, 2000);
                } else {
                    alert("Rename failed: " + (data.detail || "Unknown error"));
                    btn.disabled = false;
                    if (btnText) btnText.textContent = originalText;
                }
            } catch (err) {
                alert("Network error during rename.");
                btn.disabled = false;
                if (btnText) btnText.textContent = originalText;
            }
        });
    }

    function bindMarkDownloadedButton(btn) {
        btn.addEventListener("click", async () => {
            const url = btn.dataset.url;

            btn.disabled = true;
            const btnText = btn.querySelector("span");
            const originalText = btnText ? btnText.textContent : "Download";
            if (btnText) btnText.textContent = "Marking...";

            try {
                const res = await fetch("/api/spreadsheet/mark-downloaded", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ url }),
                });
                const data = await res.json();
                if (res.ok && data.success) {
                    const card = btn.closest(".spreadsheet-post-card");
                    if (card) {
                        const badge = card.querySelector(".status-badge");
                        if (badge) {
                            badge.className = "status-badge status-downloaded";
                            badge.textContent = "DOWNLOADED";
                        }
                        const actionsContainer = card.querySelector(".card-actions");
                        const folderBadge = card.querySelector(".card-folder-badge");
                        const identifier = folderBadge ? folderBadge.textContent.trim() : "";
                        const suffixInput = card.querySelector(".rename-suffix-input");
                        const currentSuffix = (suffixInput ? suffixInput.value.trim() : "") || data.suffix || card.dataset.suffix || "";
                        card.dataset.suffix = currentSuffix;
                        const matchedPost = allPosts.find(p => p.link === url || p.rectified_link === url);
                        if (matchedPost) {
                            matchedPost.status = "DOWNLOADED";
                            if (currentSuffix) matchedPost.suffix = currentSuffix;
                        }
                        if (actionsContainer) {
                            actionsContainer.innerHTML = buildDownloadedActionsHtml(url, identifier, currentSuffix);
                            attachCardEventListeners(actionsContainer);
                        }
                        updateStatusCounts(allPosts);
                    }
                } else {
                    alert("Failed to mark as DOWNLOADED: " + (data.detail || "Unknown error"));
                    btn.disabled = false;
                    if (btnText) btnText.textContent = originalText;
                }
            } catch (err) {
                alert("Network error while updating status.");
                btn.disabled = false;
                if (btnText) btnText.textContent = originalText;
            }
        });
    }

    function bindRevertButton(btn) {
        btn.addEventListener("click", async () => {
            const url = btn.dataset.url;
            btn.disabled = true;
            const btnText = btn.querySelector("span");
            const originalText = btnText ? btnText.textContent : "Revert";
            if (btnText) btnText.textContent = "Reverting...";

            try {
                const res = await fetch("/api/spreadsheet/revert-download", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ url }),
                });
                const data = await res.json();
                if (res.ok && data.success) {
                    const newStatus = data.status || "S3";
                    const card = btn.closest(".spreadsheet-post-card");
                    const matchedPost = allPosts.find(p => p.link === url || p.rectified_link === url);
                    if (matchedPost) {
                        matchedPost.status = newStatus;
                        if (data.suffix !== undefined) matchedPost.suffix = data.suffix;
                    }
                    if (card) {
                        const badge = card.querySelector(".status-badge");
                        if (badge) {
                            badge.className = `status-badge ${newStatus === "RENAMED" ? "status-renamed" : "status-s3"}`;
                            badge.textContent = newStatus;
                        }
                        const actionsContainer = card.querySelector(".card-actions");
                        if (actionsContainer && matchedPost) {
                            actionsContainer.innerHTML = buildActiveActionsHtml(matchedPost);
                            attachCardEventListeners(actionsContainer);
                        }
                    }
                    updateStatusCounts(allPosts);
                } else {
                    alert("Revert failed: " + (data.detail || "Unknown error"));
                    btn.disabled = false;
                    if (btnText) btnText.textContent = originalText;
                }
            } catch (err) {
                alert("Network error during revert.");
                btn.disabled = false;
                if (btnText) btnText.textContent = originalText;
            }
        });
    }

    function bindOpenFolderButton(btn) {
        btn.addEventListener("click", async () => {
            try {
                await fetch("/api/spreadsheet/open-folder", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ identifier: btn.dataset.identifier }),
                });
            } catch (err) {
                console.error("Failed to open folder", err);
            }
        });
    }

    function bindCopySuffixButton(btn) {
        btn.addEventListener("click", async () => {
            const suffix = btn.dataset.suffix || "";
            if (!suffix) return;

            try {
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    await navigator.clipboard.writeText(suffix);
                } else {
                    const tempInput = document.createElement("textarea");
                    tempInput.value = suffix;
                    document.body.appendChild(tempInput);
                    tempInput.select();
                    document.execCommand("copy");
                    document.body.removeChild(tempInput);
                }

                const btnText = btn.querySelector("span");
                const originalText = btnText ? btnText.textContent : "Copy";
                if (btnText) btnText.textContent = "Copied ✓";
                btn.style.background = "rgba(34, 197, 94, 0.25)";
                btn.style.color = "rgb(74, 222, 128)";
                setTimeout(() => {
                    if (btnText) btnText.textContent = originalText;
                    btn.style.background = "";
                    btn.style.color = "";
                }, 2000);
            } catch (err) {
                console.error("Failed to copy suffix", err);
            }
        });
    }

    function attachCardEventListeners(root) {
        bindMediaTiles(root);
        bindSuggestionPills(root);
        root.querySelectorAll(".btn-rename-post").forEach(bindRenameButton);
        root.querySelectorAll(".btn-mark-downloaded").forEach(bindMarkDownloadedButton);
        root.querySelectorAll(".btn-revert-downloaded").forEach(bindRevertButton);
        root.querySelectorAll(".btn-open-card-folder").forEach(bindOpenFolderButton);
        root.querySelectorAll(".btn-copy-suffix").forEach(bindCopySuffixButton);
    }

    // ── Helpers ──────────────────────────────────────────────────
    function showError(message) {
        statusTitle.textContent = "Error";
        statusSpinner.style.display = "none";
        progressBar.style.width = "100%";
        progressBar.style.background = "var(--error-color)";
        statusMessage.innerHTML = `<span style="color: var(--error-color); font-weight: 600;">Error:</span> ${message}`;
    }

    function escapeHTML(str) {
        if (!str) return "";
        return str.replace(/[&<>'"]/g, tag => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[tag] || tag));
    }
});
