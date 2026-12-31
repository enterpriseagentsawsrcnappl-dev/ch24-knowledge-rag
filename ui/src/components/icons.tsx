export type IconName = 'overview' | 'api' | 'book' | 'about' | 'tools' | 'code' | 'check';

const PATHS: Record<IconName, string> = {
  overview: 'M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z',
  api: 'M8 6 3 12l5 6M16 6l5 6-5 6M14 4l-4 16',
  book: 'M4 4h6a2 2 0 0 1 2 2v14a2 2 0 0 0-2-2H4zM20 4h-6a2 2 0 0 0-2 2v14a2 2 0 0 1 2-2h6z',
  about: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8h.01M11 12h1v5h1',
  tools: 'M14 6l4 4-9 9H5v-4zM3 21h6',
  code: 'M9 7 4 12l5 5M15 7l5 5-5 5',
  check: 'M4 12l5 5L20 6',
};

/** Small outline icon used in the left menu. Decorative: the label next to it names the item. */
export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={PATHS[name]} />
    </svg>
  );
}
