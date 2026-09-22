import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { startErrorReporting } from '@/lib/errorReporting';
import App from './App';
import './index.css';

// Started before the app renders, so a crash while mounting is reported rather
// than being the one class of failure nothing sees. Not awaited: the SDK loads
// in its own chunk and the first paint should not wait for it — the window
// between here and it being ready is a few milliseconds of a page that has not
// drawn yet. Nothing is downloaded at all without a DSN (T28.2).
void startErrorReporting();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
