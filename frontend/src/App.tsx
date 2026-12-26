import React, { useState } from 'react';
import Orb from './components/Orb';
import Panel from './components/Panel';
import { BridgeClient } from './bridge/client';
import './styles/globals.css';

type OrbState = 'idle' | 'listening' | 'thinking' | 'working' | 'speaking' | 'approval' | 'error' | 'disconnected';

function App() {
  const [state, setState] = useState<OrbState>('idle');
  const bridgeRef = React.useRef<BridgeClient | null>(null);

  return (
    <div className="app">
      <div className="orb-panel">
        <Orb state={state} />
        <div className="dev-switcher">
          <div className="dev-switcher-title">Dev Mode</div>
          <div className="dev-switcher-buttons">
            {['idle', 'listening', 'thinking', 'working', 'speaking', 'approval', 'error', 'disconnected'].map((s) => (
              <button
                key={s}
                className={`dev-btn ${s === state ? 'active' : ''}`}
                onClick={() => setState(s as OrbState)}
              >
                {s.charAt(0).toUpperCase() + s.slice(1)}
              </button>
            ))}
          </div>
        </div>
      </div>
      <Panel bridge={bridgeRef.current} />
    </div>
  );
}

export default App;
