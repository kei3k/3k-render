import os
import logging
import pickle
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

class YouTubeUploader:
    """
    Handles YouTube Authentication and Uploading via Data API v3.
    """
    
    SCOPES = ['https://www.googleapis.com/auth/youtube.upload', 'https://www.googleapis.com/auth/youtube']

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def authenticate_account(self, credentials_file: str, token_file: str):
        """
        Authenticate using OAuth2 and return the youtube service object.
        """
        creds = None
        if os.path.exists(token_file):
            try:
                with open(token_file, 'rb') as token:
                    creds = pickle.load(token)
            except Exception as e:
                self.logger.warning(f"Failed to load token: {e}")

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                self.logger.info("Refreshing expired token...")
                creds.refresh(Request())
            else:
                self.logger.info("Starting new OAuth flow...")
                flow = InstalledAppFlow.from_client_secrets_file(credentials_file, self.SCOPES)
                creds = flow.run_local_server(port=0)
            
            # Save the credentials for the next run
            with open(token_file, 'wb') as token:
                pickle.dump(creds, token)
        
        return build('youtube', 'v3', credentials=creds)

    def upload_video(self, service, video_file: str, metadata: dict, max_retries: int = 3) -> str:
        """
        Upload a video to YouTube.
        
        Args:
            service: Authenticated YouTube Resource.
            video_file (str): Path to video.
            metadata (dict): {title, description, tags, privacy_status, category_id, publish_at}
            max_retries (int): Max retry attempts for transient errors.
            
        Returns:
            str: Video ID.
        """
        import time
        import random
        
        self.logger.info(f"Uploading {video_file}...")
        
        # Build status block
        status_body = {
            'privacyStatus': metadata.get('privacy_status', 'private'),
            'selfDeclaredMadeForKids': False
        }
        
        # Scheduled publishing — set publishAt (ISO 8601 UTC)
        publish_at = metadata.get('publish_at')
        if publish_at:
            status_body['privacyStatus'] = 'private'  # Must be private for scheduled
            status_body['publishAt'] = publish_at
            self.logger.info(f"Scheduled publish at: {publish_at}")
        
        body = {
            'snippet': {
                'title': metadata.get('title', 'Untitled Video'),
                'description': metadata.get('description', ''),
                'tags': metadata.get('tags', []),
                'categoryId': metadata.get('category_id', '10')  # 10 is Music
            },
            'status': status_body
        }

        media = MediaFileUpload(video_file, chunksize=10*1024*1024, resumable=True)
        
        request = service.videos().insert(
            part=','.join(body.keys()),
            body=body,
            media_body=media
        )

        # Exponential backoff retry for transient errors
        response = None
        retry_count = 0
        
        while response is None:
            try:
                status, response = request.next_chunk()
                if status:
                    self.logger.info(f"Uploaded {int(status.progress() * 100)}%")
                    retry_count = 0  # Reset on success
            except Exception as e:
                error_str = str(e)
                # Retry on quota/transient errors (403, 429, 500, 503)
                is_retryable = any(code in error_str for code in ['403', '429', '500', '503', 'quota', 'Quota'])
                
                if is_retryable and retry_count < max_retries:
                    retry_count += 1
                    wait_time = (2 ** retry_count) + random.random() * 2
                    self.logger.warning(f"Retryable error: {e}. Retry {retry_count}/{max_retries} in {wait_time:.1f}s...")
                    time.sleep(wait_time)
                else:
                    self.logger.error(f"Upload failed: {e}")
                    raise

        video_id = response.get('id')
        self.logger.info(f"Upload ready! Video ID: {video_id}")
        return video_id
    
    def upload_to_multiple_accounts(self, video_file: str, metadata: dict, accounts_config: list) -> dict:
        """
        Batch upload to multiple accounts.
        """
        results = {}
        for acc in accounts_config:
            creds_file = acc.get('credentials_file')
            token_file = acc.get('token_file')
            chan_id = acc.get('channel_id')
            
            self.logger.info(f"Processing upload for channel ID: {chan_id}")
            try:
                service = self.authenticate_account(creds_file, token_file)
                vid_id = self.upload_video(service, video_file, metadata)
                results[chan_id] = vid_id
            except Exception as e:
                self.logger.error(f"Failed to upload for {chan_id}: {e}")
                results[chan_id] = f"Error: {str(e)}"
                
        return results
