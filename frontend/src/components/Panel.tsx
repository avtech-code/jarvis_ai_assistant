import React, { useState } from 'react';
import { BridgeClient } from '../bridge/client';

type TabKey = 'conversation' | 'tasks' | 'approvals' | 'system';

interface ConversationItem {
  id: string;
  speaker: 'user' | 'jarvis';
  text: string;
  timestamp: string;
}

interface ApprovalItem {
  id: string;
  taskId: string;
  action: string;
  detail: string;
}

interface PanelProps {
  onClose?: () => void;
  bridge?: BridgeClient | null;
}

const INITIAL_CONVERSATION: ConversationItem[] = [
  { id: '1', speaker: 'jarvis', text: 'All systems nominal, sir. Local neural bridge online and awaiting your command.', timestamp: '10:00:00' },
  { id: '2', speaker: 'user', text: 'Run a quick diagnostic on the workspace.', timestamp: '10:00:15' },
  { id: '3', speaker: 'jarvis', text: 'Workspace sandbox verified. Brain and Body safety gates are armed and synchronized.', timestamp: '10:00:16' },
];

const MOCK_TASKS = [
  { id: 'T-01', title: 'Monitor Voice Wakeword', meta: 'openWakeWord · 16kHz', progress: 100, status: 'ACTIVE' },
  { id: 'T-02', title: 'Index Long-Term Memory', meta: 'SQLite + sqlite-vec', progress: 72, status: 'RUNNING' },
  { id: 'T-03', title: 'Prepare Desktop Lease', meta: 'Body Gate · X11', progress: 35, status: 'STANDBY' },
];

const INITIAL_APPROVALS: ApprovalItem[] = [
  {
    id: 'A-01',
    taskId: 'task_402',
    action: 'file_delete',
    detail: 'Request to remove temporary cache file inside workspace/default/tmp.log',
  },
];

const Panel: React.FC<PanelProps> = ({ bridge }) => {
  const [activeTab, setActiveTab] = useState<TabKey>('conversation');
  const [conversation, setConversation] = useState<ConversationItem[]>(INITIAL_CONVERSATION);
  const [approvals, setApprovals] = useState<ApprovalItem[]>(INITIAL_APPROVALS);
  const [inputValue, setInputValue] = useState('');

  const sendMessage = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputValue.trim()) return;
    const text = inputValue.trim();
    setConversation((prev) => [
      ...prev,
      { id: Date.now().toString(), speaker: 'user', text, timestamp: new Date().toLocaleTimeString() },
    ]);
    setInputValue('');
  };

  const resolveApproval = (id: string) => {
    setApprovals((prev) => prev.filter((item) => item.id !== id));
  };

  return (
    <div className="panel-container">
      <div className="panel-tabs">
        <button className={`tab ${activeTab === 'conversation' ? 'active' : ''}`} onClick={() => setActiveTab('conversation')}>
          Conversation
        </button>
        <button className={`tab ${activeTab === 'tasks' ? 'active' : ''}`} onClick={() => setActiveTab('tasks')}>
          Tasks
        </button>
        <button className={`tab ${activeTab === 'approvals' ? 'active' : ''}`} onClick={() => setActiveTab('approvals')}>
          Approvals
          {approvals.length > 0 && <span className="tab-badge">{approvals.length}</span>}
        </button>
        <button className={`tab ${activeTab === 'system' ? 'active' : ''}`} onClick={() => setActiveTab('system')}>
          System
        </button>
      </div>

      <div className="panel-content">
        {activeTab === 'conversation' && (
          <div className="conversation-panel">
            <div className="messages">
              {conversation.map((m) => (
                <div key={m.id} className={`message ${m.speaker}`}>
                  <div className="message-meta">
                    <span className="speaker">{m.speaker === 'user' ? 'USER' : 'J.A.R.V.I.S.'}</span>
                    <span className="timestamp">{m.timestamp}</span>
                  </div>
                  <div className="text">{m.text}</div>
                </div>
              ))}
            </div>
            <div className="input-area">
              <form onSubmit={sendMessage}>
                <input
                  type="text"
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  placeholder="Enter command or query..."
                  autoComplete="off"
                />
                <button type="submit" className="send-btn">Transmit</button>
              </form>
            </div>
          </div>
        )}

        {activeTab === 'tasks' && (
          <div className="tab-view">
            {MOCK_TASKS.map((t) => (
              <div key={t.id} className="hud-card">
                <div className="hud-card-header">
                  <span className="hud-card-title">{t.id} // {t.title}</span>
                  <span className="hud-card-meta">{t.status} · {t.progress}%</span>
                </div>
                <div className="hud-card-desc">{t.meta}</div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${t.progress}%` }} />
                </div>
              </div>
            ))}
          </div>
        )}

        {activeTab === 'approvals' && (
          <div className="tab-view">
            {approvals.length === 0 ? (
              <div className="hud-card">
                <div className="hud-card-header">
                  <span className="hud-card-title">No Pending Approvals</span>
                  <span className="hud-card-meta">ALL CLEAR</span>
                </div>
                <div className="hud-card-desc">The body safety gate has no actions awaiting confirmation.</div>
              </div>
            ) : (
              approvals.map((a) => (
                <div key={a.id} className="hud-card amber">
                  <div className="hud-card-header">
                    <span className="hud-card-title">Approval Required // {a.action}</span>
                    <span className="hud-card-meta">{a.taskId}</span>
                  </div>
                  <div className="hud-card-desc">{a.detail}</div>
                  <div className="approval-actions">
                    <button className="btn-allow" onClick={() => resolveApproval(a.id)}>Authorize</button>
                    <button className="btn-deny" onClick={() => resolveApproval(a.id)}>Deny</button>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'system' && (
          <div className="tab-view">
            <div className="sys-grid">
              <div className="sys-stat">
                <div className="sys-stat-label">Bridge Endpoint</div>
                <div className="sys-stat-value">127.0.0.1:8765</div>
              </div>
              <div className="sys-stat">
                <div className="sys-stat-label">Safety Policy</div>
                <div className="sys-stat-value">body/permissions.toml</div>
              </div>
              <div className="sys-stat">
                <div className="sys-stat-label">Desktop Lease</div>
                <div className="sys-stat-value">EXCLUSIVE · 300s</div>
              </div>
              <div className="sys-stat">
                <div className="sys-stat-label">LLM Runtime</div>
                <div className="sys-stat-value">OLLAMA · LOCAL</div>
              </div>
            </div>
            <div className="hud-card">
              <div className="hud-card-header">
                <span className="hud-card-title">Security Protocol</span>
                <span className="hud-card-meta">ARMED</span>
              </div>
              <div className="hud-card-desc">
                The brain requests actions; the Rust body enforces permissions and handles user approvals directly.
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="panel-footer">
        <span className="footer-hint">LOCAL BRIDGE // ZERO-CLOUD MODE</span>
        <button
          className="stop-btn"
          onClick={() => {
            if (bridge) {
              bridge.send({ type: 'stop', reason: 'User emergency stop' });
            }
          }}
        >
          Emergency Stop
        </button>
      </div>
    </div>
  );
};

export default React.memo(Panel);
