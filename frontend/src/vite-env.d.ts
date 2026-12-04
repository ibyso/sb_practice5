/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** API 기본 주소 (기본값 http://localhost:8000) */
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
