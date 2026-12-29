import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

const sidebars: SidebarsConfig = {
  docs: [
    'intro',
    'install',
    'safety',
    {
      type: 'category',
      label: 'Commands',
      collapsed: false,
      items: ['commands/sort', 'commands/audit', 'commands/dedup', 'commands/undo', 'commands/clean'],
    },
    'dates',
    'docker',
    'troubleshooting',
    'upgrading',
    'development',
  ],
};

export default sidebars;
