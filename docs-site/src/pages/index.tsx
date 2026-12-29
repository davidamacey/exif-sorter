import type {ReactNode} from 'react';
import Link from '@docusaurus/Link';
import CodeBlock from '@theme/CodeBlock';
import Layout from '@theme/Layout';

import styles from './index.module.css';

type Photo = {name: string; stamp: string; scene: string};

const beach: Photo = {name: 'IMG_0412.HEIC', stamp: "'23 7 4", scene: styles.sea};
const dusk: Photo = {name: 'GX010087.MP4', stamp: "'23 7 4", scene: styles.dusk};
const forest: Photo = {name: 'DSC_9921.JPG', stamp: "'23 10 14", scene: styles.forest};
const snow: Photo = {name: 'IMG-20231225-WA0001.jpg', stamp: "'23 12 25", scene: styles.snow};

const loose = [forest, beach, snow, dusk];
const folders = [
  {name: '2023-07-04', photos: [beach, dusk]},
  {name: '2023-10-14', photos: [forest]},
  {name: '2023-12-25', photos: [snow]},
];

const promises = [
  {
    title: 'Deleting takes a typed word',
    text: 'Duplicates are set aside, not removed. To delete one you type “delete”. No flag or script can do it for you.',
  },
  {
    title: 'Nothing is overwritten',
    text: 'Two different photos named IMG_1.jpg are both kept. The second one gets a number.',
  },
  {
    title: 'Every byte is compared',
    text: 'Files count as duplicates only when they are exactly the same. A move to another drive is checked before the original goes.',
  },
  {
    title: 'Every run can be reversed',
    text: 'Each change is written to a log in your library. One command puts the files back.',
  },
];

const commands = [
  {name: 'sort', text: 'Move or copy an import into date folders.', example: 'exif-sorter sort ~/import ~/Pictures'},
  {name: 'audit', text: 'Find files in the wrong date folder, and fix them. Albums that you named stay whole.', example: 'exif-sorter audit ~/Pictures --fix'},
  {name: 'dedup', text: 'Set exact copies aside to look through.', example: 'exif-sorter dedup ~/Pictures'},
  {name: 'undo', text: 'Put files back where they were before a run.', example: 'exif-sorter undo 00_logs/sort_….log'},
];

function Picture({photo}: {photo: Photo}): ReactNode {
  return (
    <span className={`${styles.photo} ${photo.scene}`}>
      <span className={styles.stamp}>{photo.stamp}</span>
    </span>
  );
}

function Illustration(): ReactNode {
  return (
    <div
      className={styles.illustration}
      role="img"
      aria-label="Four loose photos and videos are sorted into three folders named by date">
      <div className={styles.loose}>
        {loose.map((photo) => (
          <div key={photo.name} className={styles.looseItem}>
            <Picture photo={photo} />
            <span className={styles.fileName}>{photo.name}</span>
          </div>
        ))}
      </div>
      <div className={styles.command}>exif-sorter sort ~/import ~/Pictures</div>
      <div className={styles.folders}>
        {folders.map((folder) => (
          <div key={folder.name} className={styles.folder}>
            <span className={styles.folderName}>{folder.name}</span>
            <span className={styles.folderPhotos}>
              {folder.photos.map((photo) => (
                <Picture key={photo.name} photo={photo} />
              ))}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function Home(): ReactNode {
  return (
    <Layout description="Sort photos, videos, and audio into folders by the date they were taken, without losing a file.">
      <header className={styles.hero}>
        <div className={styles.heroInner}>
          <div>
            <h1 className={styles.title}>Every photo in the folder for its day</h1>
            <p className={styles.lead}>
              EXIF Sorter reads the date each photo, video, and recording was made and files it
              there. It checks the library you already have, too, and it is built to never lose a file.
            </p>
            <div className={styles.actions}>
              <Link className={styles.primary} to="/docs/">
                Get started
              </Link>
              <Link className={styles.secondary} to="/docs/safety">
                How files are protected
              </Link>
            </div>
          </div>
          <Illustration />
        </div>
      </header>

      <main>
        <section className={styles.section}>
          <h2>Made for photos you cannot replace</h2>
          <div className={styles.promises}>
            {promises.map((promise) => (
              <div key={promise.title}>
                <h3>{promise.title}</h3>
                <p>{promise.text}</p>
              </div>
            ))}
          </div>
        </section>

        <section className={styles.band}>
          <div className={styles.section}>
            <h2>What you can do</h2>
            <div className={styles.commands}>
              {commands.map((command) => (
                <Link key={command.name} className={styles.commandRow} to={`/docs/commands/${command.name}`}>
                  <span className={styles.commandName}>{command.name}</span>
                  <span className={styles.commandText}>{command.text}</span>
                  <code className={styles.commandExample}>{command.example}</code>
                </Link>
              ))}
            </div>
          </div>
        </section>

        <section className={styles.section}>
          <h2>Try it without changing anything</h2>
          <div className={styles.install}>
            <div>
              <h3>With pip</h3>
              <p>
                Needs Python 3.11 or later and <Link to="/docs/install">ExifTool</Link>.
              </p>
              <CodeBlock language="bash">
                {'pip install exif-sorter\nexif-sorter sort ~/import ~/Pictures --dry-run'}
              </CodeBlock>
            </div>
            <div>
              <h3>With Docker</h3>
              <p>
                Nothing else to install. <Link to="/docs/docker">More about Docker</Link>
              </p>
              <CodeBlock language="bash">
                {'docker run --rm \\\n  -v ~/import:/input:ro -v ~/Pictures:/output:ro \\\n  davidamacey/exif-sorter sort /input /output --dry-run'}
              </CodeBlock>
            </div>
          </div>
        </section>
      </main>
    </Layout>
  );
}
