import React from 'react';
import {createRoot} from 'react-dom/client';
import '@astryxdesign/core/reset.css';
import '@astryxdesign/core/astryx.css';
import {Theme} from '@astryxdesign/core/theme';
import {themes} from './astryx-themes.js';
import Dashboard from './pages/dashboard';
createRoot(document.getElementById('root')!).render(<Theme theme={themes.deskpanel} mode="dark"><Dashboard/></Theme>);
