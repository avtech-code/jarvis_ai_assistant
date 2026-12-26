import React, { useEffect, useRef, useState } from 'react';
import Orb, { AudioFreq, OrbState } from './components/Orb';
import { BridgeClient } from './bridge/client';
import { BridgeMessage } from './bridge/messages';
import './styles/globals.css';

const STATE_SUBTITLE: Record<OrbState, string> = {
  idle: 'STANDBY // NO ACTIVE TASK',
  listening: 'VOICE FREQUENCY CAPTURE ACTIVE',
  thinking: 'AWAITING BRAIN RESPONSE',
  working: 'EXECUTING TASK PIPELINE',
  speaking: 'AUDIO PLAYBACK ACTIVE',
  approval: 'BODY GATE: AWAITING USER APPROVAL',
  error: 'ERROR / STOPPED',
  disconnected: '',
};

interface TaskItem {
  id: string;
  name: string;
  status: 'queued' | 'running' | 'done' | 'failed';
  progress: number | null;
  startedAt: number;
}

interface MessageItem {
  id: string;
  speaker: 'user' | 'jarvis' | 'system';
  text: string;
  time: string;
}

interface ApprovalItem {
  id: string;
  task_id: string;
  action: string;
}

interface SystemMetrics {
  cpuPercent: number | null;
  ramPercent: number | null;
  gpuPercent: number | null;
  fps: number;
  cores: number | null;
  jsHeapMb: number | null;
  audioLevel: number;
}

const SPECTRUM_BARS = 24;

function CircularGauge({
  label,
  value,
  unit = '%',
}: {
  label: string;
  value: number | null;
  unit?: string;
}) {
  const r = 34;
  const circ = 2 * Math.PI * r;
  const clamped = value === null ? 0 : Math.max(0, Math.min(100, value));
  const offset = circ * (1 - clamped / 100);
  return (
    <div className="gauge-card">
      <svg width="82" height="82" viewBox="0 0 86 86">
        <circle cx="43" cy="43" r={r} fill="none" stroke="rgba(255,170,34,0.16)" strokeWidth="5" />
        <circle
          cx="43"
          cy="43"
          r={r}
          fill="none"
          stroke={value === null ? 'rgba(255,170,34,0.28)' : '#ffaa22'}
          strokeWidth="5"
          strokeDasharray={circ}
          strokeDashoffset={offset}
          strokeLinecap="round"
          transform="rotate(-90 43 43)"
          style={{
            transition: 'stroke-dashoffset 0.35s ease',
            filter: value === null ? 'none' : 'drop-shadow(0 0 6px rgba(255, 175, 40, 0.7))',
          }}
        />
        <text x="43" y="47" textAnchor="middle" className="gauge-value">
          {value === null ? 'N/A' : `${Math.round(clamped)}${unit}`}
        </text>
      </svg>
      <span className="gauge-label">{label}</span>
    </div>
  );
}

function nowTime() {
  return new Date().toLocaleTimeString([], { hour12: true });
}

function formatElapsed(startedAt: number, now: number) {
  const sec = Math.max(0, Math.floor((now - startedAt) / 1000));
  if (sec < 60) return `${sec}s`;
  return `${Math.floor(sec / 60)}m ${sec % 60}s`;
}

function App() {
  const [state, setState] = useState<OrbState>('disconnected');
  const [clock, setClock] = useState(() => nowTime());
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [bridgeOnline, setBridgeOnline] = useState(false);
  const [connectedAt, setConnectedAt] = useState<number | null>(null);
  const [showTokenModal, setShowTokenModal] = useState(false);
  const [tokenInput, setTokenInput] = useState(() => localStorage.getItem('jarvis_bridge_token') || '');
  const [micActive, setMicActive] = useState(false);
  const [leaseActive, setLeaseActive] = useState<string | null>(null);
  const [inputValue, setInputValue] = useState('');
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [freq, setFreq] = useState<AudioFreq>({ level: 0, bass: 0, mid: 0, high: 0 });
  const [bins, setBins] = useState<number[]>(() => Array(SPECTRUM_BARS).fill(0));

  const [metrics, setMetrics] = useState<SystemMetrics>(() => ({
    cpuPercent: null,
    ramPercent: null,
    gpuPercent: null,
    fps: 0,
    cores: typeof navigator !== 'undefined' && navigator.hardwareConcurrency ? navigator.hardwareConcurrency : null,
    jsHeapMb: null,
    audioLevel: 0,
  }));

  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [messages, setMessages] = useState<MessageItem[]>([
    {
      id: 'init',
      speaker: 'system',
      text: 'Bridge offline. Click "WS LINK :8765" to connect, or "MIC OFF" to react to your voice.',
      time: nowTime(),
    },
  ]);

  const bridgeRef = useRef<BridgeClient | null>(null);
  const logEndRef = useRef<HTMLDivElement | null>(null);
  const micCleanupRef = useRef<(() => void) | null>(null);
  const micActiveRef = useRef(false); // bridge callbacks must see the current value
  const taskSeqRef = useRef(0);

  // Real FPS measurement via requestAnimationFrame
  useEffect(() => {
    let frames = 0;
    let lastSample = performance.now();
    let rafId = 0;

    const tick = (now: number) => {
      frames += 1;
      const elapsed = now - lastSample;
      if (elapsed >= 1000) {
        const measuredFps = Math.round((frames * 1000) / elapsed);
        frames = 0;
        lastSample = now;
        const mem = (performance as Performance & { memory?: { usedJSHeapSize: number } }).memory;
        const heapMb = mem ? Math.round(mem.usedJSHeapSize / (1024 * 1024)) : null;
        setMetrics((prev) => ({ ...prev, fps: measuredFps, jsHeapMb: heapMb }));
      }
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, []);

  // Real clock & elapsed timer tick
  useEffect(() => {
    const id = setInterval(() => {
      setClock(nowTime());
      setNowMs(Date.now());
    }, 1000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    const onFs = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', onFs);
    return () => document.removeEventListener('fullscreenchange', onFs);
  }, []);

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    return () => {
      micCleanupRef.current?.();
      bridgeRef.current?.disconnect();
    };
  }, []);

  // Automatically fetch local bridge token and connect on startup (no manual paste)
  useEffect(() => {
    let cancelled = false;
    const autoConnect = async () => {
      let token = '';
      try {
        // Only the Vite dev server provides this; built apps use the saved token.
        const res = await fetch('/api/bridge-token');
        if (res.ok) {
          const json = await res.json();
          if (typeof json.token === 'string') token = json.token.trim();
        }
      } catch {
        /* fall back to the saved token */
      }
      token = token || localStorage.getItem('jarvis_bridge_token') || '';
      if (!token || cancelled) return;
      setTokenInput(token);
      connectWithToken(token);
    };
    autoConnect();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pushLog = (speaker: 'user' | 'jarvis' | 'system', text: string) => {
    setMessages((prev) => [...prev, { id: `${Date.now()}-${Math.random()}`, speaker, text, time: nowTime() }]);
  };

  const toggleMic = async () => {
    if (micActive) {
      micCleanupRef.current?.();
      micCleanupRef.current = null;
      micActiveRef.current = false;
      setMicActive(false);
      setFreq({ level: 0, bass: 0, mid: 0, high: 0 });
      setBins(Array(SPECTRUM_BARS).fill(0));
      setMetrics((prev) => ({ ...prev, audioLevel: 0 }));
      setState(bridgeOnline ? 'idle' : 'disconnected');
      pushLog('system', 'Microphone frequency analyzer stopped.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 128;
      analyser.smoothingTimeConstant = 0.72;
      source.connect(analyser);

      const data = new Uint8Array(analyser.frequencyBinCount);
      let rafId = 0;

      const sample = () => {
        rafId = requestAnimationFrame(sample);
        analyser.getByteFrequencyData(data);

        const len = data.length;
        const bassEnd = Math.floor(len * 0.2);
        const midEnd = Math.floor(len * 0.55);

        let bassSum = 0;
        let midSum = 0;
        let highSum = 0;
        let total = 0;

        for (let i = 0; i < len; i++) {
          const v = data[i] / 255;
          total += v;
          if (i < bassEnd) bassSum += v;
          else if (i < midEnd) midSum += v;
          else highSum += v;
        }

        const bass = bassSum / Math.max(1, bassEnd);
        const mid = midSum / Math.max(1, midEnd - bassEnd);
        const high = highSum / Math.max(1, len - midEnd);
        const level = Math.min(100, Math.round((total / len) * 185));

        const nextBins: number[] = [];
        const step = Math.max(1, Math.floor(len / SPECTRUM_BARS));
        for (let b = 0; b < SPECTRUM_BARS; b++) {
          nextBins.push(data[b * step] / 255);
        }

        setFreq({ level, bass, mid, high });
        setBins(nextBins);
        setMetrics((prev) => ({ ...prev, audioLevel: level }));
        setState((s) => {
          if (level > 12 && s === 'idle') return 'listening';
          if (level <= 6 && s === 'listening') return 'idle';
          return s;
        });
      };

      sample();
      micCleanupRef.current = () => {
        cancelAnimationFrame(rafId);
        stream.getTracks().forEach((t) => t.stop());
        ctx.close().catch(() => {});
      };

      micActiveRef.current = true;
      setMicActive(true);
      setState('listening');
      pushLog('system', 'Microphone active — orb frequency now reacts to your voice.');
    } catch {
      pushLog('system', 'Microphone access denied or unavailable.');
    }
  };

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  };

  const handleBridgeMessage = (msg: BridgeMessage) => {
    if (msg.type === 'approval_needed') {
      setApprovals((prev) => [
        ...prev,
        { id: `${Date.now()}-${Math.random()}`, task_id: msg.task_id, action: msg.action },
      ]);
      setState('approval');
      pushLog('system', `Approval requested for ${msg.task_id}: ${msg.action}`);
      return;
    }

    if (msg.type === 'lease_granted') {
      setLeaseActive(msg.task_id);
      setState('working');
      pushLog('system', `Desktop lease granted to ${msg.task_id}`);
      return;
    }

    if (msg.type === 'lease_revoked') {
      setLeaseActive(null);
      setState('idle');
      pushLog('system', `Desktop lease revoked: ${msg.reason || 'completed'}`);
      return;
    }

    if (msg.type === 'audio_chunk') {
      const level = typeof msg.level === 'number' ? Math.max(0, Math.min(100, msg.level * 100)) : 0;
      if (!micActiveRef.current) {
        setMetrics((prev) => ({ ...prev, audioLevel: level }));
        setFreq({ level, bass: level / 120, mid: level / 100, high: level / 140 });
      }
      if (msg.is_speech) setState('listening');
      return;
    }

    if (msg.type === 'barge_in') {
      setState('listening');
      pushLog('system', 'Barge-in received; playback interrupted.');
      return;
    }

    if (msg.type === 'stop') {
      setLeaseActive(null);
      setState('error');
      pushLog('system', `Emergency stop received: ${msg.reason || 'triggered'}`);
      return;
    }

    if (msg.type === 'event') {
      const data = msg.data || {};
      if (msg.kind === 'system_metrics') {
        setMetrics((prev) => ({
          ...prev,
          cpuPercent: typeof data.cpu === 'number' ? data.cpu : prev.cpuPercent,
          ramPercent: typeof data.ram === 'number' ? data.ram : prev.ramPercent,
          gpuPercent: typeof data.gpu === 'number' ? data.gpu : prev.gpuPercent,
        }));
      } else if (msg.kind === 'chat_reply' && typeof data.text === 'string') {
        pushLog('jarvis', data.text);
        setState('idle');
      } else if (msg.kind === 'task_started' && data.id) {
        setTasks((prev) => [
          ...prev.filter((t) => t.id !== String(data.id)),
          {
            id: String(data.id),
            name: String(data.name || data.text || 'Background task'),
            status: 'running',
            progress: typeof data.progress === 'number' ? data.progress : null,
            startedAt: Date.now(),
          },
        ]);
        setState('working');
      } else if (msg.kind === 'task_progress' && data.id) {
        setTasks((prev) =>
          prev.map((t) =>
            t.id === String(data.id)
              ? { ...t, progress: typeof data.progress === 'number' ? data.progress : t.progress, status: 'running' }
              : t,
          ),
        );
      } else if (msg.kind === 'task_done' && data.id) {
        setTasks((prev) =>
          prev.map((t) =>
            t.id === String(data.id)
              ? { ...t, progress: 100, status: data.ok === false ? 'failed' : 'done' }
              : t,
          ),
        );
        setState('idle');
      } else if (msg.kind) {
        pushLog('system', `Event: ${msg.kind}`);
      }
    }
  };

  const connectWithToken = (token: string) => {
    localStorage.setItem('jarvis_bridge_token', token);
    const client = new BridgeClient(token);
    client.onMessage(handleBridgeMessage);
    client.onStatus((online) => {
      setBridgeOnline(online);
      setConnectedAt(online ? Date.now() : null);
      setState(online ? 'idle' : 'disconnected');
      if (!online) setLeaseActive(null);
    });
    bridgeRef.current?.disconnect();
    bridgeRef.current = client;

    client
      .connect()
      .then(() => {
        setShowTokenModal(false);
        pushLog('system', 'Connected to ws://127.0.0.1:8765.');
      })
      .catch(() => {
        if (bridgeRef.current !== client) return; // replaced by a newer attempt
        setBridgeOnline(false);
        setConnectedAt(null);
        setState('disconnected');
        pushLog('system', 'Connection failed. Check that the brain server is running and token matches ~/.jarvis/data/bridge_secret.');
      });
  };

  const handleBridgeClick = () => {
    if (bridgeOnline) {
      bridgeRef.current?.disconnect();
      bridgeRef.current = null;
      setBridgeOnline(false);
      setConnectedAt(null);
      setLeaseActive(null);
      setState('disconnected');
      pushLog('system', 'Disconnected from bridge.');
      return;
    }
    setShowTokenModal(true);
  };

  const runCommand = (raw: string) => {
    if (!raw) return;
    if (raw === '/clear') {
      setMessages([]);
      return;
    }

    pushLog('user', raw);

    if (raw.startsWith('/bg ')) {
      const label = raw.slice(4).trim();
      if (!label) return;
      const id = String(++taskSeqRef.current);
      setTasks((prev) => [
        ...prev,
        { id, name: label, status: 'queued', progress: null, startedAt: Date.now() },
      ]);
      if (bridgeOnline && bridgeRef.current) {
        bridgeRef.current.send({ type: 'event', kind: 'bg_start', data: { id, text: label } });
        pushLog('system', `Sent background task #${id} to brain.`);
        setState('working');
      } else {
        pushLog('system', `Queued locally as #${id} (bridge offline — not sent to brain).`);
      }
      return;
    }

    if (raw === '/tasks') {
      if (tasks.length === 0) {
        pushLog('system', 'No background processes.');
      } else {
        pushLog('system', tasks.map((t) => `#${t.id} ${t.name} [${t.status}]`).join(' · '));
      }
      return;
    }

    if (raw.startsWith('/cancel ')) {
      const target = raw.slice(8).trim().replace(/^#/, '');
      const exists = tasks.some((t) => t.id === target);
      if (exists) {
        setTasks((prev) => prev.filter((t) => t.id !== target));
        if (bridgeOnline && bridgeRef.current) {
          bridgeRef.current.send({ type: 'event', kind: 'bg_cancel', data: { id: target } });
        }
        pushLog('system', `Removed task #${target}.`);
      } else {
        pushLog('system', `No task found with ID #${target}.`);
      }
      return;
    }

    if (bridgeOnline && bridgeRef.current) {
      bridgeRef.current.send({ type: 'event', kind: 'user_command', data: { text: raw } });
      setState('thinking');
    } else {
      pushLog('system', 'Message not sent: bridge is offline.');
    }
  };

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    const raw = inputValue.trim();
    if (!raw) return;
    setInputValue('');
    runCommand(raw);
  };

  const resolveApproval = (id: string, allowed: boolean) => {
    const item = approvals.find((a) => a.id === id);
    setApprovals((prev) => {
      const next = prev.filter((a) => a.id !== id);
      if (next.length === 0 && state === 'approval') setState(bridgeOnline ? 'idle' : 'disconnected');
      return next;
    });
    if (item) {
      pushLog('system', `${allowed ? 'Authorized' : 'Denied'} ${item.task_id} (${item.action}).`);
    }
  };

  const cancelTask = (id: string) => {
    setTasks((prev) => prev.filter((t) => t.id !== id));
    if (bridgeOnline && bridgeRef.current) {
      bridgeRef.current.send({ type: 'event', kind: 'bg_cancel', data: { id } });
    }
    pushLog('system', `Cancelled task #${id}.`);
  };

  const haloScale = 1 + freq.bass * 0.22 + freq.level / 400;
  const haloOpacity = Math.min(0.75, 0.32 + freq.level / 180);

  return (
    <div className="app">
      <div className="visor-corner tl" aria-hidden="true" />
      <div className="visor-corner tr" aria-hidden="true" />
      <div className="visor-corner bl" aria-hidden="true" />
      <div className="visor-corner br" aria-hidden="true" />

      <header className="hud-topbar">
        <div className="hud-brand">
          <span className="hud-brand-title">J.A.R.V.I.S.</span>
        </div>

        <div className="hud-telemetry">
          <span className="hud-status">
            <span className="hud-dot" />
            {state}
          </span>
          <button
            className={`bridge-pill ${micActive ? 'online' : ''}`}
            onClick={toggleMic}
            title="Enable microphone so orb frequency reacts to your voice"
          >
            {micActive ? 'MIC LIVE' : 'MIC OFF'}
          </button>
          <button
            className={`bridge-pill ${bridgeOnline ? 'online' : ''}`}
            onClick={handleBridgeClick}
            title="Connect/Disconnect localhost WebSocket bridge"
          >
            {bridgeOnline ? 'WS LIVE :8765' : 'WS LINK :8765'}
          </button>
          <button className="bridge-pill" onClick={toggleFullscreen} title="Toggle fullscreen HUD">
            {isFullscreen ? 'EXIT FS' : 'FULLSCREEN'}
          </button>
          <span>{clock}</span>
          <button
            className="stop-btn"
            onClick={() => {
              bridgeRef.current?.send({ type: 'stop', reason: 'User emergency stop' });
              setLeaseActive(null);
              setState('error');
              pushLog('system', 'Emergency stop issued.');
            }}
          >
            Abort
          </button>
        </div>
      </header>

      <main className="hud-stage">
        <div className="hud-floor-grid" aria-hidden="true" />

        {/* LEFT 3D WING: REAL SYSTEM METRICS & BACKGROUND PROCESSES */}
        <aside className="hud-col left">
          <div className="hud-widget">
            <div className="hud-widget-head">
              <span>System Metrics</span>
              <span>{bridgeOnline ? 'BRIDGE LIVE' : 'LOCAL ONLY'}</span>
            </div>
            <div className="gauge-grid">
              <CircularGauge label="CPU" value={metrics.cpuPercent} />
              <CircularGauge label="RAM" value={metrics.ramPercent} />
              <CircularGauge label="GPU" value={metrics.gpuPercent} />
              <CircularGauge label="Audio" value={micActive || bridgeOnline ? metrics.audioLevel : null} />
            </div>
            <div className="meta-strip">
              <span>CORES: {metrics.cores ?? 'N/A'}</span>
              <span>HEAP: {metrics.jsHeapMb !== null ? `${metrics.jsHeapMb} MB` : 'N/A'}</span>
              <span>FPS: {metrics.fps}</span>
            </div>
            <div className="meta-strip" style={{ borderTop: 'none', paddingTop: 2, marginTop: 2 }}>
              <span>LEASE: {leaseActive ?? 'NONE'}</span>
              <span>UP: {connectedAt ? formatElapsed(connectedAt, nowMs) : 'OFFLINE'}</span>
            </div>
          </div>

          <div className="hud-widget grow">
            <div className="hud-widget-head">
              <span>Background Processes</span>
              <span>{tasks.length}</span>
            </div>
            {tasks.length === 0 ? (
              <div className="log-text" style={{ color: 'var(--muted)' }}>
                No active processes. Use /bg &lt;task&gt; to queue.
              </div>
            ) : (
              tasks.map((t) => (
                <div key={t.id} className="task-item">
                  <div className="task-row">
                    <span>#{t.id} {t.name}</span>
                    <span>
                      {t.progress !== null ? `${t.progress}%` : t.status.toUpperCase()} · {formatElapsed(t.startedAt, nowMs)}
                      <button className="task-cancel" onClick={() => cancelTask(t.id)} title="Cancel task">×</button>
                    </span>
                  </div>
                  {t.progress !== null && (
                    <div className="task-bar">
                      <div className="task-bar-fill" style={{ width: `${t.progress}%` }} />
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </aside>

        {/* CENTER: 3D HOLOGRAPHIC ARC REACTOR / NEURAL CORE */}
        <section className="center-core">
          <div className="orb-ring-frame">
            <div
              className="orb-halo-pulse"
              style={{ transform: `scale(${haloScale})`, opacity: haloOpacity }}
              aria-hidden="true"
            />
            <div className="orb-radar-sweep" aria-hidden="true" />
            <svg className="orb-svg" viewBox="0 0 400 400" aria-hidden="true">
              <circle cx="200" cy="200" r="194" fill="none" stroke="#ffaa22" strokeWidth="1" strokeOpacity="0.38" strokeDasharray="2 7" />
              <g className="spin-cw">
                <circle cx="200" cy="200" r="182" fill="none" stroke="#ffe08a" strokeWidth="1.6" strokeOpacity="0.72" strokeDasharray="64 26 14 26" />
              </g>
              <g className="spin-ccw">
                <circle cx="200" cy="200" r="168" fill="none" stroke="#ffaa22" strokeWidth="1.1" strokeOpacity="0.54" strokeDasharray="28 36 8 36" />
              </g>
              <g className="spin-cw-fast">
                <circle cx="200" cy="200" r="152" fill="none" stroke="#ff9900" strokeWidth="1" strokeOpacity="0.46" strokeDasharray="10 22" />
              </g>
              <line x1="200" y1="2" x2="200" y2="22" stroke="#ffe08a" strokeWidth="1.3" strokeOpacity="0.75" />
              <line x1="200" y1="378" x2="200" y2="398" stroke="#ffe08a" strokeWidth="1.3" strokeOpacity="0.75" />
              <line x1="2" y1="200" x2="22" y2="200" stroke="#ffe08a" strokeWidth="1.3" strokeOpacity="0.75" />
              <line x1="378" y1="200" x2="398" y2="200" stroke="#ffe08a" strokeWidth="1.3" strokeOpacity="0.75" />
            </svg>
            <Orb state={state} audioLevel={metrics.audioLevel} freq={freq} />
          </div>

          <div className="core-status-text">{state}</div>
          {STATE_SUBTITLE[state] && <div className="core-sub">{STATE_SUBTITLE[state]}</div>}

          <div className="spectrum">
            {bins.map((val, i) => (
              <div
                key={i}
                className={`spectrum-bar ${!micActive ? 'idle-anim' : ''}`}
                style={
                  micActive
                    ? {
                        height: `${Math.max(4, Math.round(val * 28))}px`,
                        opacity: 0.45 + val * 0.55,
                      }
                    : {
                        animationDelay: `${(i * 0.06).toFixed(2)}s`,
                        opacity: bridgeOnline && (state === 'speaking' || state === 'listening') ? 0.85 : 0.25,
                      }
                }
              />
            ))}
          </div>
        </section>

        {/* RIGHT 3D WING: FULL-HEIGHT CHAT PANEL (+ COMPACT APPROVAL BANNER) */}
        <aside className="hud-col right">
          {approvals.length > 0 && (
            <div className="hud-widget">
              <div className="hud-widget-head">
                <span>Body Approval Gate</span>
                <span>{approvals.length} PENDING</span>
              </div>
              {approvals.map((a) => (
                <div key={a.id} style={{ marginBottom: 6 }}>
                  <div className="log-who">{a.task_id}</div>
                  <div className="log-text">{a.action}</div>
                  <div className="approval-actions">
                    <button className="btn-deny" onClick={() => resolveApproval(a.id, false)}>Deny</button>
                    <button className="btn-allow" onClick={() => resolveApproval(a.id, true)}>Allow</button>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="hud-widget grow">
            <div className="hud-widget-head">
              <span>Chat</span>
              <span className="quick-cmds">
                <button className="quick-cmd-chip" type="button" onClick={() => runCommand('/tasks')}>/tasks</button>
                <button className="quick-cmd-chip" type="button" onClick={() => runCommand('/clear')}>/clear</button>
              </span>
            </div>
            <div className="log-feed">
              {messages.map((m) => (
                <div key={m.id}>
                  <div className="log-who">
                    {m.speaker === 'user' ? 'USER' : m.speaker === 'jarvis' ? 'J.A.R.V.I.S.' : 'SYSTEM'}
                    <span className="log-time">{m.time}</span>
                  </div>
                  <div className="log-text">{m.text}</div>
                </div>
              ))}
              <div ref={logEndRef} />
            </div>
          </div>
        </aside>
      </main>

      <footer className="hud-cmdbar">
        <form onSubmit={handleSend}>
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="Chat message, /bg <task>, /tasks, /cancel <id>, or /clear..."
            autoComplete="off"
          />
          <button type="submit">Send</button>
        </form>
      </footer>

      {showTokenModal && (
        <div className="token-modal-backdrop" onClick={() => setShowTokenModal(false)}>
          <div className="token-modal" onClick={(e) => e.stopPropagation()}>
            <div className="token-modal-title">Bridge Authentication // ws://127.0.0.1:8765</div>
            <div className="token-modal-hint">
              Paste the secret token from ~/.jarvis/data/bridge_secret to connect to the local brain server.
            </div>
            <input
              type="password"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Bridge secret token..."
              autoFocus
            />
            <div className="token-modal-actions">
              <button className="btn-deny" type="button" onClick={() => setShowTokenModal(false)}>
                Cancel
              </button>
              <button
                className="btn-allow"
                type="button"
                onClick={() => connectWithToken(tokenInput.trim())}
              >
                Connect
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
