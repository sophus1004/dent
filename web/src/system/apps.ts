// DENT와 스튜디오는 따로 된 두 페이지다(같은 API 서버, 화면 파일도 따로 묶는다: index.html · studio/index.html).
// 서로 가는 주소를 한 곳에 둔다. 두 서비스는 늘 새 탭으로 서로를 연다.
export const DENT_URL = '/'
export const STUDIO_URL = '/studio/'

/** 그 주소를 새 탭으로 연다(⌘K처럼 링크가 아닌 곳에서). */
export function openInNewTab(url: string): void {
  window.open(url, '_blank', 'noopener')
}
