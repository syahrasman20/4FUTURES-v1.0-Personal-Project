# utils/cloud_backup.py
from pydrive2.auth import GoogleAuth
from pydrive2.drive import GoogleDrive
from utils.logger import logger
from utils.config_loader import config
from pathlib import Path
import time

class CloudBackup:
    """
    A placeholder class for handling automatic backups to a cloud service.
    This can be extended to support services like Google Drive, Dropbox, or S3.
    """
    def __init__(self):
        self.enabled = config.get('CLOUD_BACKUP_ENABLED', False)
        self.interval_hours = config.get('CLOUD_BACKUP_INTERVAL_HOURS', 24)
        self.last_backup_time = 0
        
        self.drive = None # Initialize drive to None
        self.folder_id = config.get('GOOGLE_DRIVE_FOLDER_ID')

        if self.enabled:
            logger.info("Cloud backup is enabled.")
            self._initialize_client()
        else:
            logger.info("Cloud backup is disabled.")

    def _initialize_client(self):
        """
        Initializes the Google Drive client using PyDrive2.
        Requires 'client_secrets.json' and 'settings.yaml' for authentication.
        """
        try:
            gauth = GoogleAuth()
            # Try to load saved client credentials
            gauth.LoadCredentialsFile("data/model_weights/gdrive_credentials.json")
            if gauth.credentials is None:
                # Authenticate if they're not there
                gauth.LocalWebserverAuth()
            elif gauth.access_token_expired:
                # Refresh them if expired
                gauth.Refresh()
            else:
                # Initialize the saved creds
                gauth.Authorize()
            # Save the current credentials to a file
            gauth.SaveCredentialsFile("data/model_weights/gdrive_credentials.json")
            self.drive = GoogleDrive(gauth)
            logger.info("Google Drive client initialized successfully.")
            
            if not self.folder_id:
                logger.warning("GOOGLE_DRIVE_FOLDER_ID not set in config. Backups will be saved to root.")
            
        except Exception as e:
            logger.error(f"Failed to initialize Google Drive client: {e}")
            logger.error("Please ensure 'client_secrets.json' is in the project root and you have authenticated PyDrive2.")
            logger.error("You might need to run a separate script or follow PyDrive2's authentication guide for the first time.")
            self.enabled = False # Disable backup if client fails to initialize

    def backup_file(self, file_path):
        """
        Uploads a file to the specified cloud folder.
        """
        if not self.enabled or not self.drive:
            logger.warning("Cannot back up file: cloud backup is disabled or client not initialized.")
            return

        file_path = Path(file_path)
        if not file_path.exists():
            logger.error(f"Cannot back up file: {file_path} does not exist.")
            return
            
        try:
            file_name = file_path.name
            
            # Create a PyDriveFile object
            gfile = self.drive.CreateFile({'title': file_name})
            
            # Set the parent folder if folder_id is provided
            if self.folder_id:
                gfile['parents'] = [{'id': self.folder_id}]
            
            gfile.SetContentFile(file_path)
            gfile.Upload()
            logger.info(f"Successfully backed up {file_name} to Google Drive.")
        except Exception as e:
            logger.error(f"Failed to back up {file_name} to Google Drive: {e}")

    def run_backup_cycle(self):
        """
        Checks if it's time to perform a backup and runs it if needed.
        This can be called periodically from the main bot loop.
        """
        if not self.enabled:
            return
            
        current_time = time.time()
        if (current_time - self.last_backup_time) > (self.interval_hours * 3600):
            logger.info("Scheduled cloud backup starting...")
            
            project_root = Path(__file__).resolve().parents[1] # Go up two levels from utils to project root
            trade_history_path = project_root / config.get('TRADE_HISTORY_FILE', 'data/trade_history.csv')
            self.backup_file(trade_history_path)
            
            self.last_backup_time = current_time
            logger.info("Scheduled cloud backup complete.")