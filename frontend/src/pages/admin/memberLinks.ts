// 회원 상세·등록 화면에서 목록으로 돌아갈 때 검색 조건(?list=…)을 유지합니다.
export function listPath(list: string | null): string {
  return `/admin/members${list ? `?${list}` : ''}`;
}

export function withList(path: string, list: string | null): string {
  return `${path}${list ? `?list=${encodeURIComponent(list)}` : ''}`;
}
