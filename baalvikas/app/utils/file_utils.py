import os
import uuid
import shutil
from pathlib import Path
from typing import Optional, BinaryIO
from datetime import datetime
from loguru import logger
from fastapi import UploadFile, HTTPException
from config import Config


class FileUtils:
    """
    Utilities for file handling, validation, and cleanup.
    Ensures privacy-compliant temporary file management.
    """
    
    @staticmethod
    def generate_unique_filename(extension: str = "mp4") -> str:
        """
        Generate a unique filename with timestamp and UUID.
        
        Args:
            extension: File extension (default: mp4)
            
        Returns:
            Unique filename string
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8]
        return f"{timestamp}_{unique_id}.{extension}"
    
    @staticmethod
    def validate_video_file(file: UploadFile) -> None:
        """
        Validate uploaded video file.
        
        Args:
            file: Uploaded file object
            
        Raises:
            HTTPException: If validation fails
        """
        # Check if file exists
        if not file:
            raise HTTPException(status_code=400, detail="No file uploaded")
        
        # Check file extension
        allowed_extensions = [".mp4", ".avi", ".mov", ".mkv", ".webm"]
        file_ext = Path(file.filename).suffix.lower()
        
        if file_ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type. Allowed: {', '.join(allowed_extensions)}"
            )
        
        # Check content type
        allowed_content_types = [
            "video/mp4",
            "video/avi",
            "video/x-msvideo",
            "video/quicktime",
            "video/x-matroska",
            "video/webm",
        ]

        raw_content_type = (file.content_type or "").strip().lower()
        base_content_type = raw_content_type.split(";")[0].strip()

        # Browsers may send codec-qualified MIME types, e.g.:
        # "video/webm;codecs=vp9,opus". Validate by base type.
        if base_content_type and (
            base_content_type not in allowed_content_types
            and not base_content_type.startswith("video/")
        ):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid content type: {file.content_type}"
            )
        
        logger.info(f"Video file validated: {file.filename} ({file.content_type})")
    
    @staticmethod
    async def save_upload_file(
        upload_file: UploadFile,
        destination_dir: Path = Config.TEMP_DIR
    ) -> Path:
        """
        Save uploaded file to temporary directory.
        
        Args:
            upload_file: FastAPI UploadFile object
            destination_dir: Directory to save file
            
        Returns:
            Path to saved file
        """
        try:
            # Validate file
            FileUtils.validate_video_file(upload_file)
            
            # Generate unique filename
            original_ext = Path(upload_file.filename).suffix
            unique_filename = FileUtils.generate_unique_filename(
                extension=original_ext.lstrip(".")
            )
            
            # Create full path
            file_path = destination_dir / unique_filename
            
            # Save file
            with open(file_path, "wb") as buffer:
                content = await upload_file.read()
                
                # Check file size
                file_size_mb = len(content) / (1024 * 1024)
                if file_size_mb > Config.MAX_VIDEO_SIZE_MB:
                    raise HTTPException(
                        status_code=400,
                        detail=f"File too large: {file_size_mb:.2f}MB. Max: {Config.MAX_VIDEO_SIZE_MB}MB"
                    )
                
                buffer.write(content)
            
            logger.info(f"File saved: {file_path} ({file_size_mb:.2f}MB)")
            return file_path
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to save upload file: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    
    @staticmethod
    def cleanup_file(file_path: Path) -> None:
        """
        Delete a file safely. Privacy-critical function.
        
        Args:
            file_path: Path to file to delete
        """
        try:
            if file_path.exists():
                file_path.unlink()
                logger.info(f"File deleted: {file_path}")
            else:
                logger.warning(f"File not found for deletion: {file_path}")
        except Exception as e:
            logger.error(f"Failed to delete file {file_path}: {str(e)}")
    
    @staticmethod
    def cleanup_files(*file_paths: Path) -> None:
        """
        Delete multiple files safely.
        
        Args:
            *file_paths: Variable number of file paths to delete
        """
        for file_path in file_paths:
            FileUtils.cleanup_file(file_path)
    
    @staticmethod
    def cleanup_directory(directory: Path, max_age_hours: int = 24) -> int:
        """
        Clean up old files in a directory.
        
        Args:
            directory: Directory to clean
            max_age_hours: Maximum age of files in hours
            
        Returns:
            Number of files deleted
        """
        if not directory.exists():
            return 0
        
        deleted_count = 0
        current_time = datetime.now().timestamp()
        max_age_seconds = max_age_hours * 3600
        
        try:
            for file_path in directory.iterdir():
                if file_path.is_file():
                    file_age = current_time - file_path.stat().st_mtime
                    if file_age > max_age_seconds:
                        file_path.unlink()
                        deleted_count += 1
                        logger.info(f"Cleaned up old file: {file_path}")
        except Exception as e:
            logger.error(f"Error during directory cleanup: {str(e)}")
        
        logger.info(f"Cleanup complete: {deleted_count} files deleted from {directory}")
        return deleted_count
    
    @staticmethod
    def get_file_size_mb(file_path: Path) -> float:
        """
        Get file size in megabytes.
        
        Args:
            file_path: Path to file
            
        Returns:
            File size in MB
        """
        if not file_path.exists():
            return 0.0
        
        size_bytes = file_path.stat().st_size
        return size_bytes / (1024 * 1024)
    
    @staticmethod
    def ensure_directory(directory: Path) -> None:
        """
        Ensure directory exists, create if it doesn't.
        
        Args:
            directory: Directory path
        """
        directory.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Directory ensured: {directory}")


class VideoFileContext:
    """
    Context manager for automatic video file cleanup.
    Ensures files are deleted even if processing fails.
    
    Usage:
        async with VideoFileContext(upload_file) as video_path:
            # Process video
            results = process_video(video_path)
        # File automatically deleted here
    """
    
    def __init__(self, upload_file: UploadFile):
        self.upload_file = upload_file
        self.video_path: Optional[Path] = None
        self.related_files: list[Path] = []
    
    async def __aenter__(self) -> Path:
        """
        Save the uploaded file and return its path.
        """
        self.video_path = await FileUtils.save_upload_file(self.upload_file)
        return self.video_path
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """
        Clean up the video file and any related files.
        """
        files_to_delete = [self.video_path] + self.related_files
        FileUtils.cleanup_files(*files_to_delete)
        
        if exc_type:
            logger.error(f"Error during video processing: {exc_val}")
        
        return False  # Don't suppress exceptions
    
    def add_related_file(self, file_path: Path) -> None:
        """
        Add a related file to be cleaned up (e.g., extracted audio).
        
        Args:
            file_path: Path to related file
        """
        self.related_files.append(file_path)


def schedule_cleanup_task():
    """
    Schedule periodic cleanup of temporary directories.
    Should be called on application startup.
    """
    import asyncio
    
    async def cleanup_loop():
        while True:
            try:
                # Clean up files older than 24 hours
                FileUtils.cleanup_directory(Config.TEMP_DIR, max_age_hours=24)
                FileUtils.cleanup_directory(Config.UPLOAD_DIR, max_age_hours=24)
                
                # Wait 1 hour before next cleanup
                await asyncio.sleep(3600)
            except Exception as e:
                logger.error(f"Error in cleanup task: {str(e)}")
                await asyncio.sleep(3600)
    
    # Start cleanup task in background
    asyncio.create_task(cleanup_loop())
    logger.info("Scheduled cleanup task started")
