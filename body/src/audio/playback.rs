// Speaker output that stops at once when the user starts talking (barge-in).

use crate::bridge::messages::{AudioPlayback, BridgeMessage};

/// Controls audio playback on the body's speaker.
///
/// Supports barge-in: playback stops immediately when the user starts speaking.
///
/// In this phase, the actual rodio output stream is stubbed because it requires
// system ALSA libraries. The types and message structures are defined so the
// bridge can carry audio_playback messages once rodio is wired up on a machine
// with libasound2-dev installed.

pub struct AudioPlaybackController {
    barge_in_detected: std::sync::atomic::AtomicBool,
}

impl AudioPlaybackController {
    pub fn new() -> Result<Self, Box<dyn std::error::Error + Send + Sync>> {
        Ok(Self {
            barge_in_detected: std::sync::atomic::AtomicBool::new(false),
        })
    }

    /// Play PCM audio data (s16le format).
    ///
    /// Returns an error in this phase because rodio/system ALSA is not available.
    pub fn play(
        &mut self,
        _samples: &[i16],
        _sample_rate: u32,
    ) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
        self.barge_in_detected
            .store(false, std::sync::atomic::Ordering::Relaxed);
        Err("audio playback requires rodio with libasound2-dev; not available in this build".into())
    }

    /// Stop playback immediately (called on barge-in).
    pub fn stop(&mut self) {
        self.barge_in_detected
            .store(true, std::sync::atomic::Ordering::Relaxed);
    }

    /// Check if barge-in was detected (user spoke during playback).
    pub fn is_barge_in_detected(&self) -> bool {
        self.barge_in_detected
            .load(std::sync::atomic::Ordering::Relaxed)
    }

    /// Mark that barge-in has been handled and reset.
    pub fn clear_barge_in(&mut self) {
        self.barge_in_detected
            .store(false, std::sync::atomic::Ordering::Relaxed);
    }
}

impl Default for AudioPlaybackController {
    fn default() -> Self {
        Self::new().expect("failed to initialize audio playback")
    }
}

/// Plays an AudioPlayback message on the body's speaker.
pub fn play_audio_playback(
    _controller: &mut AudioPlaybackController,
    _playback: &AudioPlayback,
) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    Err("audio playback requires rodio with libasound2-dev; not available in this build".into())
}

/// Decode base64-encoded PCM s16le samples.
pub fn decode_base64_to_samples(
    data: &str,
) -> Result<Vec<i16>, Box<dyn std::error::Error + Send + Sync>> {
    use base64::{Engine as _};
    let bytes = base64::engine::general_purpose::STANDARD.decode(data)?;
    let mut samples = Vec::with_capacity(bytes.len() / 2);
    for chunk in bytes.chunks(2) {
        if chunk.len() == 2 {
            samples.push(i16::from_le_bytes([chunk[0], chunk[1]]));
        }
    }
    Ok(samples)
}

#[cfg(test)]
mod tests {
    use super::*;
    use base64::Engine;

    #[test]
    fn test_decode_base64_to_samples() {
        let original: &[i16] = &[0, 1000, -1000];
        let encoded = base64::engine::general_purpose::STANDARD.encode(
            original.iter().flat_map(|s| s.to_le_bytes()).collect::<Vec<u8>>(),
        );
        let decoded = decode_base64_to_samples(&encoded).unwrap();
        assert_eq!(decoded, original);
    }

    #[test]
    fn test_barge_in_controller_default() {
        let controller = AudioPlaybackController::default();
        assert!(!controller.is_barge_in_detected());
    }

    #[test]
    fn test_play_returns_error_without_rodio() {
        let mut controller = AudioPlaybackController::default();
        let result = controller.play(&[0, 1, -1], 16000);
        assert!(result.is_err());
        assert!(result
            .unwrap_err()
            .to_string()
            .contains("rodio"));
    }
}
