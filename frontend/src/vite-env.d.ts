/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Set only for the browser-only (GitHub Pages) build: TA'AL's API address. */
  readonly VITE_TAAL_API?: string;
  readonly VITE_LICENSE_SCREENS?: string;
}
