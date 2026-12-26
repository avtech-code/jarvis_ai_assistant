// Voice activity detection.
// Uses an energy-based fallback (Silero VAD would require additional model
// loading; energy-based is practical and dependency-free).

use crate::audio::capture::CaptureConfig;

/// Voice activity detector using short-term energy.
///
/// For each chunk of PCM i16 samples, computes the root-mean-square (RMS)
/// energy and compares it against a threshold. Returns true if speech is
/// detected.
pub struct Vad {
    config: CaptureConfig,
    energy_threshold: f32,
    /// Number of consecutive speech frames needed to declare speech onset.
    speech_frames_required: u32,
    /// Number of consecutive non-speech frames needed to declare speech end.
    silence_frames_required: u32,
    speech_frame_count: u32,
    silence_frame_count: u32,
    in_speech: bool,
}

impl Vad {
    pub fn new(config: &CaptureConfig) -> Self {
        Self {
            config: config.clone(),
            energy_threshold: 0.02, // RMS threshold for speech detection
            speech_frames_required: 2,
            silence_frames_required: 10,
            speech_frame_count: 0,
            silence_frame_count: 0,
            in_speech: false,
        }
    }

    /// Process one chunk of PCM i16 samples. Returns true if speech is
    /// detected in this chunk (considering hysteresis).
    pub fn is_speech(&mut self, samples: &[i16]) -> bool {
        if samples.is_empty() {
            self.reset_counts();
            return false;
        }

        let rms = compute_rms(samples);
        let is_energetic = rms > self.energy_threshold;

        if is_energetic {
            self.speech_frame_count += 1;
            self.silence_frame_count = 0;

            if !self.in_speech && self.speech_frame_count >= self.speech_frames_required {
                self.in_speech = true;
                return true;
            }
            if self.in_speech {
                return true;
            }
            false
        } else {
            self.silence_frame_count += 1;
            self.speech_frame_count = 0;

            if self.in_speech && self.silence_frame_count >= self.silence_frames_required {
                self.in_speech = false;
                return false;
            }
            if self.in_speech {
                return true; // still in speech during hangover
            }
            false
        }
    }

    fn reset_counts(&mut self) {
        self.speech_frame_count = 0;
        self.silence_frame_count = 0;
    }

    /// Set the energy threshold (RMS). Lower = more sensitive.
    pub fn set_threshold(&mut self, threshold: f32) {
        self.energy_threshold = threshold;
    }

    /// Returns whether the VAD currently considers speech active.
    pub fn is_active(&self) -> bool {
        self.in_speech
    }
}

/// Compute root-mean-square energy of PCM i16 samples.
fn compute_rms(samples: &[i16]) -> f32 {
    if samples.is_empty() {
        return 0.0;
    }
    let sum: f64 = samples
        .iter()
        .map(|&s| (s as f64) * (s as f64))
        .sum::<f64>()
        / samples.len() as f64;
    sum.sqrt() as f32 / 32768.0 // normalize to 0.0-1.0 range
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_vad_silence_not_speech() {
        let config = CaptureConfig::default();
        let mut vad = Vad::new(&config);
        let silence: [i16; 100] = [0; 100];
        assert!(!vad.is_speech(&silence));
    }

    #[test]
    fn test_vad_loud_sound_is_speech() {
        let config = CaptureConfig::default();
        let mut vad = Vad::new(&config);
        // Loud enough to cross threshold with multiple frames
        let loud: [i16; 100] = [20000; 100];
        // First frame may not trigger (needs speech_frames_required=2)
        let _first = vad.is_speech(&loud);
        let second = vad.is_speech(&loud);
        assert!(second, "second loud frame should be detected as speech");
    }

    #[test]
    fn test_vad_hysteresis() {
        let config = CaptureConfig::default();
        let mut vad = Vad::new(&config);

        let loud: [i16; 100] = [20000; 100];
        let quiet: [i16; 100] = [100; 100];

        // Enter speech
        let _ = vad.is_speech(&loud);
        assert!(vad.is_speech(&loud));
        assert!(vad.is_active());

        // Silence for many frames should end speech
        for _ in 0..20 {
            vad.is_speech(&quiet);
        }
        assert!(!vad.is_active());
    }

    #[test]
    fn test_compute_rms() {
        let samples: [i16; 4] = [0, 32767, -32768, 0];
        let rms = compute_rms(&samples);
        assert!(rms > 0.0);
        assert!(rms <= 1.0);
    }

    #[test]
    fn test_compute_rms_empty() {
        assert_eq!(compute_rms(&[]), 0.0);
    }
}
