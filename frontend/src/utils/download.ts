// 받은 Blob 을 브라우저 다운로드로 저장합니다 (api.download 결과용).

export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  // 클릭 처리 뒤에 URL 을 해제합니다.
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
