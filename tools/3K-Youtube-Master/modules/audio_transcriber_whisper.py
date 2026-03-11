import whisper
import logging
from pathlib import Path
import torch

class AudioTranscriber:
    """
    Handles audio transcription using OpenAI Whisper.
    Supports multiple languages including Japanese, English, Vietnamese, etc.
    """
    def __init__(self, model_size="base", language="auto"):
        self.logger = logging.getLogger(__name__)
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.language = language
        self.logger.info(f"Loading Whisper model '{model_size}' on {self.device}, language={language}...")
        try:
            self.model = whisper.load_model(model_size, device=self.device)
        except Exception as e:
            self.logger.error(f"Failed to load Whisper model: {e}")
            raise

    def transcribe(self, audio_path: str, language: str = None) -> list[dict]:
        """
        Transcribe audio file to lyrics segments.
        
        Args:
            audio_path (str): Path to audio file.
            language (str): Override language for this call. 
                           'auto' = let Whisper detect, 'ja'/'en'/etc = force language.
            
        Returns:
            list[dict]: List of segments [{'text': '...', 'start': 0.0, 'end': 2.0}, ...]
        """
        path = Path(audio_path)
        if not path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        lang = language or self.language
        self.logger.info(f"Transcribing {audio_path} (language={lang})...")
        
        try:
            # Build transcribe kwargs
            transcribe_kwargs = {}
            if lang and lang != "auto":
                transcribe_kwargs["language"] = lang
                self.logger.info(f"Forcing language: {lang}")
            # If 'auto', don't pass language — Whisper will auto-detect
            
            result = self.model.transcribe(str(path), **transcribe_kwargs)
            
            detected_lang = result.get("language", "unknown")
            self.logger.info(f"Detected language: {detected_lang}")
            
            segments = []
            for seg in result['segments']:
                text = seg['text'].strip()
                if not text: continue
                
                segments.append({
                    'text': text,
                    'start': seg['start'],
                    'end': seg['end']
                })
                
            self.logger.info(f"Transcription complete. Found {len(segments)} segments.")
            return segments
            
        except Exception as e:
            self.logger.error(f"Transcription failed: {e}")
            raise

