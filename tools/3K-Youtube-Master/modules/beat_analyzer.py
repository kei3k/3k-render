import librosa
import numpy as np
import logging
from pathlib import Path

class BeatAnalyzer:
    """
    Analyzes audio files to detect beats, BPM, and tempo profiles using librosa.
    """
    
    def __init__(self, music_file: str):
        """
        Initialize BeatAnalyzer with an audio file.
        
        Args:
            music_file (str): Path to the audio file.
        """
        self.music_file = Path(music_file)
        if not self.music_file.exists():
            raise FileNotFoundError(f"Music file not found: {music_file}")
            
        self.y = None
        self.sr = None
        self.tempo = None
        self.beat_frames = None
        
        # Load audio immediately upon initialization
        self._load_audio()

    def _load_audio(self):
        """Load audio file using librosa."""
        logging.info(f"Loading audio file: {self.music_file}")
        try:
            self.y, self.sr = librosa.load(self.music_file, sr=None)
        except Exception as e:
            logging.error(f"Failed to load audio: {e}")
            raise

    def detect_bpm(self) -> float:
        """
        Detect the global BPM (beats per minute) of the track.
        
        Returns:
            float: Detected BPM.
        """
        if self.tempo is None:
            onset_env = librosa.onset.onset_strength(y=self.y, sr=self.sr)
            self.tempo, self.beat_frames = librosa.beat.beat_track(onset_envelope=onset_env, sr=self.sr)
            
            # librosa > 0.10.0 might return scalar or array for tempo
            if isinstance(self.tempo, np.ndarray):
                self.tempo = self.tempo[0]
                
        logging.info(f"Detected BPM: {self.tempo}")
        return float(self.tempo)

    def get_beat_times(self) -> list[float]:
        """
        Get timestamps of all detected beats.
        
        Returns:
            list[float]: List of beat timestamps in seconds.
        """
        if self.beat_frames is None:
            self.detect_bpm()
            
        beat_times = librosa.frames_to_time(self.beat_frames, sr=self.sr)
        return list(beat_times)

    def get_tempo_profile(self) -> dict:
        """
        Get detailed tempo information including BPM, beat times, and confidence.
        
        Returns:
            dict: Dictionary containing analysis results.
        """
        bpm = self.detect_bpm()
        beat_times = self.get_beat_times()
        
        # Calculate onset strength/confidence (simplified)
        onset_env = librosa.onset.onset_strength(y=self.y, sr=self.sr)
        
        return {
            'bpm': bpm,
            'beat_times': beat_times,
            'duration': librosa.get_duration(y=self.y, sr=self.sr),
            'total_beats': len(beat_times)
        }

    def get_beat_frames(self, target_fps=30) -> list[int]:
        """
        Convert beat times to video frame indices based on FPS.
        
        Args:
            target_fps (int): Target video FPS.
            
        Returns:
            list[int]: List of frame indices corresponding to beats.
        """
        beat_times = self.get_beat_times()
        return [int(t * target_fps) for t in beat_times]
