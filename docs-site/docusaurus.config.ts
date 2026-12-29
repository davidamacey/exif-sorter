import {themes as prismThemes} from 'prism-react-renderer';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';

const repo = 'https://github.com/davidamacey/exif-sorter';

const config: Config = {
  title: 'EXIF Sorter',
  tagline: 'Safely organize photos, videos, and audio into date folders',
  favicon: 'img/favicon.svg',
  future: {v4: true},
  url: 'https://davidamacey.github.io',
  baseUrl: '/exif-sorter/',
  organizationName: 'davidamacey',
  projectName: 'exif-sorter',
  onBrokenLinks: 'throw',
  onBrokenAnchors: 'throw',
  markdown: {format: 'detect', hooks: {onBrokenMarkdownLinks: 'throw'}},
  i18n: {defaultLocale: 'en', locales: ['en']},
  presets: [
    [
      'classic',
      {
        docs: {
          routeBasePath: 'docs',
          sidebarPath: './sidebars.ts',
          editUrl: `${repo}/tree/main/docs-site/`,
        },
        blog: false,
        theme: {customCss: './src/css/custom.css'},
      } satisfies Preset.Options,
    ],
  ],
  themeConfig: {
    colorMode: {respectPrefersColorScheme: true},
    navbar: {
      title: 'EXIF Sorter',
      logo: {alt: '', src: 'img/favicon.svg'},
      items: [
        {type: 'docSidebar', sidebarId: 'docs', label: 'Docs', position: 'left'},
        {to: '/docs/safety', label: 'Safety', position: 'left'},
        {href: 'https://pypi.org/project/exif-sorter/', label: 'PyPI', position: 'right'},
        {href: 'https://hub.docker.com/r/davidamacey/exif-sorter', label: 'Docker Hub', position: 'right'},
        {href: repo, label: 'GitHub', position: 'right'},
      ],
    },
    footer: {
      style: 'dark',
      links: [
        {
          title: 'Learn',
          items: [
            {label: 'Install', to: '/docs/install'},
            {label: 'How files are protected', to: '/docs/safety'},
            {label: 'Dates and timezones', to: '/docs/dates'},
          ],
        },
        {
          title: 'Commands',
          items: [
            {label: 'sort', to: '/docs/commands/sort'},
            {label: 'audit', to: '/docs/commands/audit'},
            {label: 'dedup', to: '/docs/commands/dedup'},
            {label: 'undo', to: '/docs/commands/undo'},
          ],
        },
        {
          title: 'Project',
          items: [
            {label: 'GitHub', href: repo},
            {label: 'Changelog', href: `${repo}/blob/main/CHANGELOG.md`},
            {label: 'Report a problem', href: `${repo}/issues`},
          ],
        },
      ],
      copyright: `Copyright © ${new Date().getFullYear()} David A. Macey. MIT License.`,
    },
    prism: {theme: prismThemes.github, darkTheme: prismThemes.dracula},
  } satisfies Preset.ThemeConfig,
};

export default config;
