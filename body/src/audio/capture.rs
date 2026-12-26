// Microphone capture using the cpal crate.
// Captures PCM audio from the default input device and sends it to the brain
// as audio_chunk messages over the WebSocket bridge.
//
// In this phase, the actual cpal input stream is stubbed because it requires
// system ALSA libraries. The types and message structures are defined so the
// bridge can carry audio_chunk messages once cpal is wired up on a machine
// with libasound2-dev installed.

use crate::bridge::messages::{AudioChunk, BridgeMessage};

/// Configuration for audio capture.
#[derive(Debug, Clone)]
pub struct CaptureConfig {
    pub sample_rate: u32,
    pub channels: u16,
    /// Duration of each audio chunk in milliseconds.
    pub chunk_ms: u32,
}

impl Default for CaptureConfig {
    fn default() -> Self {
        Self {
            sample_rate: 16000,
            channels: 1,
            chunk_ms: 100,
        }
    }
}

/// Captures microphone audio and invokes a callback for each chunk.
pub struct AudioCapture {
    config: CaptureConfig,
    running: std::sync::atomic::AtomicBool,
}

impl AudioCapture {
    pub fn new(config: CaptureConfig) -> Self {
        Self {
            config,
            running: std::sync::atomic::AtomicBool::new(false),
        }
    }

    /// Start capturing audio from the default input device.
    /// `on_chunk` is called with raw PCM i16 samples for each chunk.
    ///
    /// Returns an error in this phase because cpal/system ALSA is not available.
    pub fn start<F>(&mut self, _on_chunk: F) -> Result<(), Box<dyn std::error::Error + Send + Sync>>
    where
        F: FnMut(&[i16]) + Send + 'static,
    {
        Err("audio capture requires cpal with libasound2-dev; not available in this build".into())
    }

    /// Stop capturing audio.
    pub fn stop(&mut self) {
        self.running.store(false, std::sync::atomic::Ordering::Relaxed);
    }
}

/// Sends audio chunks to the brain over the bridge.
pub struct AudioStreamer {
    config: CaptureConfig,
}

impl AudioStreamer {
    pub fn new(config: CaptureConfig) -> Self {
        Self { config }
    }

    /// Create an audio_chunk message from raw PCM samples.
    pub fn make_chunk(
        &self,
        samples: &[i16],
        is_speech: bool,
        task_id: Option<&str>,
    ) -> BridgeMessage {
        let data = encode_samples_to_base64(samples);
        BridgeMessage::AudioChunk(AudioChunk {
            task_id: task_id.map(|s| s.to_string()),
            sample_rate: self.config.sample_rate as i32,
            channels: self.config.channels as i32,
            format: "s16le".to_string(),
            data,
            is_speech,
        })
    }
}

/// Encode i16 PCM samples as base64.
fn encode_samples_to_base64(samples: &[i16]) -> String {
    use base64::{Engine as _};
    let bytes: Vec<u8> = samples.iter().flat_map(|s| s.to_le_bytes()).collect();
    base64::engine::general_purpose::STANDARD.encode(&bytes)
}

#[cfg(test)]
mod tests {
    use super::*;
    use base64::Engine;

    #[test]
    fn test_encode_samples_to_base64() {
        let samples: &[i16] = &[0, 1, -1, 100, -100];
        let encoded = encode_samples_to_base64(samples);
        assert!(!encoded.is_empty());
        let _decoded = base64::engine::general_purpose::STANDARD
            .decode(&encoded)
            .expect("valid base64");
    }

    #[test]
    fn test_audio_streamer_make_chunk() {
        let config = CaptureConfig::default();
        let streamer = AudioStreamer::new(config);
        let samples: &[i16] = &[0, 1, -1];
        let msg = streamer.make_chunk(samples, true, Some("task-1"));

        match msg {
            BridgeMessage::AudioChunk(chunk) => {
                assert_eq!(chunk.task_id, Some("task-1".to_string()));
                assert_eq!(chunk.sample_rate, 16000);
                assert_eq!(chunk.channels, 1);
                assert_eq!(chunk.format, "s16le");
                assert!(chunk.is_speech);
                assert!(!chunk.data.is_empty());
            }
            _ => panic!("expected AudioChunk"),
        }
    }

    #[test]
    fn test_capture_config_default() {
        let config = CaptureConfig::default();
        assert_eq!(config.sample_rate, 16000);
        assert_eq!(config.channels, 1);
        assert_eq!(config.chunk_ms, 100);
    }

    #[test]
    fn test_capture_start_returns_error_without_cpal() {
        let config = CaptureConfig::default();
        let mut capture = AudioCapture::new(config);
        let result = capture.start(|_| {});
        assert!(result.is_err());
        assert!(result
            .unwrap_err()
            .to_string()
            .contains("cpal"));
    }
}
