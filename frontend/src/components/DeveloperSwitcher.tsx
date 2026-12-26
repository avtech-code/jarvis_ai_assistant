import React from 'react';

type OrbState =
  | 'idle'
  | 'listening'
  | 'thinking'
  | 'working'
  | 'speaking'
  | 'approval'
  | 'error'
  | 'disconnected';

const STATE_LABELS: Record<OrbState, string> = {
  idle: 'Idle',
  listening: 'Listening',
  thinking: 'Thinking',
  working: 'Working',
  speaking: 'Speaking',
  approval: 'Approval',
  error: 'Error',
  disconnected: 'Disconnected',
};

interface DeveloperSwitcherProps {
  state: OrbState;
  onChange: (state: OrbState) => void;
}

const DeveloperSwitcher: React.FC<DeveloperSwitcherProps> = ({ state, onChange }) => {
  const states: OrbState[] = [
    'idle',
    'listening',
    'thinking',
    'working',
    'speaking',
    'approval',
    'error',
    'disconnected',
  ];

  return (
    <div className="dev-switcher">
      <div className="dev-switcher-title">Dev Mode</div>
      <div className="dev-switcher-buttons">
        {states.map((s) => (
          <button
            key={s}
            className={`dev-btn ${s === state ? 'active' : ''}`}
            onClick={() => onChange(s)}
          >
            {STATE_LABELS[s]}
          </button>
        ))}
      </div>
    </div>
  );
};

export default DeveloperSwitcher;
