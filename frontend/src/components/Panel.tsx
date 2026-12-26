import React, { useState } from 'react';
import { BridgeClient } from '../bridge/client';

interface ConversationItem {
  id: string;
  speaker: 'user' | 'jarvis';
  text: string;
  timestamp: string;
}

interface PanelProps {
  onClose?: () => void;
  bridge?: BridgeClient | null;
}

const MOCK_CONVERSATION: ConversationItem[] = [
  { id: '1', speaker: 'jarvis', text: 'Jarvis online. Ready to assist.', timestamp: '10:00:00' },
  { id: '2', speaker: 'user', text: 'What time is it?', timestamp: '10:00:15' },
  { id: '3', speaker: 'jarvis', text: 'The current time is 10:00:15.', timestamp: '10:00:16' },
  { id: '4', speaker: 'user', text: 'Create a website for my bakery.', timestamp: '10:01:00' },
  { id: '5', speaker: 'jarvis', text: "I'll create HTML, CSS, and JavaScript files for your bakery website.", timestamp: '10:01:05' },
];

const Panel: React.FC<PanelProps> = ({ onClose, bridge }) => {
  const [conversation, setConversation] = useState<ConversationItem[]>(MOCK_CONVERSATION);
  const [inputValue, setInputValue] = useState('');

  const sendMessage = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputValue.trim()) return;
    setConversation((prev) => [
      ...prev,
      { id: Date.now().toString(), speaker: 'user', text: inputValue, timestamp: new Date().toLocaleTimeString() },
    ]);
    setInputValue('');
  };

  return (
    <div className="panel-container">
      <div className="panel-header">
        <div className="jarvis-logo">J</div>
        <div className="jarvis-title">Jarvis</div>
        <div className="window-controls">
          <button className="win-btn minimize" onClick={(e) => { e.stopPropagation(); }}>-</button>
          <button className="win-btn close" onClick={(e) => { e.stopPropagation(); onClose?.(); }}>&times;</button>
        </div>
      </div>

      <div className="panel-tabs">
        <button className="tab active">Conversation</button>
        <button className="tab">Tasks</button>
        <button className="tab">Approvals</button>
        <button className="tab">Settings</button>
      </div>

      <div className="panel-content">
        <div className="conversation-panel">
          <div className="messages">
            {conversation.map((m) => (
              <div key={m.id} className={`message ${m.speaker}`}>
                <span className="speaker">{m.speaker === 'user' ? 'You' : 'Jarvis'}:</span>
                <span className="text">{m.text}</span>
                <span className="timestamp">{m.timestamp}</span>
              </div>
            ))}
          </div>
          <div className="input-area">
            <form onSubmit={sendMessage}>
              <input
                type="text"
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                placeholder="Type your message..."
                autoComplete="off"
              />
              <button type="submit" className="send-btn">Send</button>
            </form>
          </div>
        </div>
      </div>

      <div className="panel-footer">
        <button className="stop-btn" onClick={() => {
          if (bridge) {
            bridge.send({
              type: 'stop',
              reason: 'User emergency stop',
            });
          }
        }}>EMERGENCY STOP</button>
      </div>
    </div>
  );
};

export default React.memo(Panel);
