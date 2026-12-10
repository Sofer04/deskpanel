import {defineTheme} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral/built';

// Quiet instrument panel: black-blue surfaces, warm white numerals, soft blue meters.
// Density is controlled here so the landscape phone keeps useful space for data.
export const deskpanelTheme = defineTheme({
  name:'deskpanel',
  extends:neutralTheme,
  tokens:{
    '--color-background-body':['#f3f5f8','#080e17'],
    '--color-background-surface':['#ffffff','#121c29'],
    '--color-background-card':['#ffffff','#121c29'],
    '--color-text-primary':['#182435','#e7edf5'],
    '--color-text-secondary':['#526175','#a2b3c8'],
    '--color-accent':['#315f9e','#83b5f7'],
    '--color-text-accent':['#315f9e','#abcfff'],
    '--color-on-accent':['#ffffff','#081421'],
    '--color-border':['#d0d8e2','#2c3949'],
    '--spacing-1':'0.2rem', '--spacing-2':'0.35rem', '--spacing-3':'0.5rem',
    '--spacing-4':'0.7rem', '--spacing-5':'0.85rem', '--spacing-6':'1rem',
    '--font-family-body':'"Segoe UI", "Roboto", sans-serif',
    '--font-family-heading':'"Segoe UI", "Roboto", sans-serif',
    '--text-body-size':'0.875rem', '--text-supporting-size':'0.75rem',
    '--text-display-1-size':'clamp(3.75rem, 9vw, 6rem)',
    '--text-display-1-line-height':'1',
    '--text-display-1-weight':'400',
    '--text-display-3-size':'2.5rem',
    '--desk-qr-size':'15rem',
    '--desk-agenda-time-width':'4.5rem',
    '--desk-agenda-height':'9rem',
  },
});
