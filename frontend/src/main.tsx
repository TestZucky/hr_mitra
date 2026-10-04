import { StrictMode } from 'react';
import { createRoot, hydrateRoot } from 'react-dom/client';
import { startErrorReporting } from '@/lib/errorReporting';
import App from './App';
import './index.css';

// Started before the app renders, so a crash while mounting is reported rather
// than being the one class of failure nothing sees. Not awaited: the SDK loads
// in its own chunk and the first paint should not wait for it, the window
// between here and it being ready is a few milliseconds of a page that has not
// drawn yet. Nothing is downloaded at all without a DSN (T28.2).
void startErrorReporting();

const root = document.getElementById('root')!;
const app = (
  <StrictMode>
    <App />
  </StrictMode>
);

// The public pages arrive already rendered (`scripts/prerender.mjs`), so React
// takes over the HTML that is there instead of drawing it again. Every other
// address gets the empty shell, `app.html`, and is drawn from nothing.
if (root.hasChildNodes()) {
  hydrateRoot(root, app);
} else {
  createRoot(root).render(app);
}
