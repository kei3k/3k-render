# AutoYouTubeEditor

A Python tool for automating video editing and YouTube uploads.

## Setup

1. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   # Note: You also need ImageMagick installed and configured for MoviePy TextClips.
   ```
   
2. **Environment Variables**
   Rename `.env.example` to `.env` and fill in your API keys if needed (though the code primarily uses JSON key files for OAuth).

3. **Google API Config**
   - Place your `client_secrets.json` (downloaded from Google Cloud Console) in the `credentials/` folder.
   - Update `config.json` to point to this credentials file.

## Usage

**Prepare Inputs:**
Place your assets in `input/`:
- `video.mp4` (Source visualization/video)
- `music.mp3` (Audio track)
- `lyrics.json` (Lyrics with timings)

**Run the tool:**

```bash
python main.py --video input/video.mp4 --music input/music.mp3 --lyrics input/lyrics.json
```

## Features
- **Beat Detection**: Syncs video loops or cuts to the music duration.
- **Lyric Overlays**: Adds styled lyrics synchronized to timecodes.
- **Format Conversion**: Generates both 16:9 (YouTube) and 9:16 (Shorts) versions.
- **Upload Automation**: Uploads to multiple YouTube channels.

## Structure

- `modules/`: Core logic (BeatAnalyzer, VideoProcessor, etc.)
- `input/`: Default source directory.
- `output/`: Generated videos and logs.
- `credentials/`: Store your verified OAuth tokens here.
