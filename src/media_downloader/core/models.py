from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, field_validator

class DownloadRequest(BaseModel):
    url: str
    suffix: Optional[str] = None
    convert_to_jpeg: bool = True

class BatchDownloadItem(BaseModel):
    url: str
    suffix: Optional[str] = None
    convert_to_jpeg: bool = True

class BatchDownloadRequest(BaseModel):
    items: List[BatchDownloadItem]

    @field_validator("items")
    @classmethod
    def validate_items_count(cls, v):
        if len(v) == 0:
            raise ValueError("At least one post URL is required.")
        if len(v) > 9:
            raise ValueError("Maximum of 9 posts can be downloaded at once.")
        return v

class OpenFolderRequest(BaseModel):
    identifier: Optional[str] = None

class ResolveUrlRequest(BaseModel):
    url: str

class SpreadsheetDownloadPostRequest(BaseModel):
    url: str
    suffix: Optional[str] = None
    rectified_link: Optional[str] = None
    convert_to_jpeg: bool = True

class SpreadsheetPostItem(BaseModel):
    datetime: str
    link: str
    rectified_link: Optional[str] = None
    username: str
    platform: Literal["instagram", "threads"]
    status: Literal["PENDING", "S3", "RENAMED", "DOWNLOADED"]
    suffix: Optional[str] = None
    comment: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    profile_bio: Optional[str] = None
    profile_usernames: Optional[List[str]] = None
    caption: Optional[str] = None
    media_files: Optional[List[str]] = None
    thumbnail_url: Optional[str] = None
    s3_prefix: Optional[str] = None
    identifier: Optional[str] = None
    published_at: Optional[str] = None
    suggestions: Optional[List[str]] = None
    media_items: Optional[List[Dict[str, str]]] = None

class SpreadsheetSyncResponse(BaseModel):
    success: bool
    posts: List[SpreadsheetPostItem]
    pending_count: int
    s3_count: int = 0
    renamed_count: int = 0
    downloaded_count: int
    message: Optional[str] = None

class SpreadsheetDownloadPendingResponse(BaseModel):
    success: bool
    total_pending: int
    succeeded: int
    failed: int
    results: List[Dict[str, Any]]

class SpreadsheetRenameRequest(BaseModel):
    url: str
    suffix: str
    rectified_link: Optional[str] = None
    from_original: bool = False

class SpreadsheetLocalDownloadRequest(BaseModel):
    url: str
    rectified_link: Optional[str] = None
