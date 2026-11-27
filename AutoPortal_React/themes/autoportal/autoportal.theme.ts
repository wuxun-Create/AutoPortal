// The autoportal theme. `astryx experimental theme editor` wrote this file once and never changes it again.
// The checked settings live in autoportal.settings.json and the generated autoportal.settings.ts;
// change them with `astryx experimental theme editor set autoportal ...`. Add your own changes below: they win over the settings.
import {defineTheme} from '@astryxdesign/core/theme';
import {autoportalSettings} from './autoportal.settings';

export const autoportalTheme = defineTheme({
  extends: autoportalSettings,
  name: 'autoportal',
});
