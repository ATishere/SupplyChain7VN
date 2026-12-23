import React from 'react';
import ReactDOM from 'react-dom/client';
import './theme/tokens.css';
import './theme/global.css';
import './index.css';
import { HashRouter } from 'react-router-dom';
import { ThemeProvider } from './theme/ThemeContext';
import App from './App';
import reportWebVitals from './reportWebVitals';

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <ThemeProvider>
      <HashRouter>
        <App />
      </HashRouter>
    </ThemeProvider>
  </React.StrictMode>
);

reportWebVitals();
