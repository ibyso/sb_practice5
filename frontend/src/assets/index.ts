// 이미지 자산 import 위치를 이 파일 한 곳에 모읍니다.
// 교체가 필요하면 이 파일만 수정합니다.
import eduLogo from './edu_logo.png';
import bike from './bike.jpg';

/** 공통 헤더·로그인 화면 로고 (logo/EDU_로고.png 복사본) */
export const logoImage: string = eduLogo;

/**
 * 로그인(첫) 화면 자전거 사진 (1280x960, 퍼블릭 도메인).
 * null 로 바꾸면 로그인 화면은 CSS 배경 자리표시자를 보여 줍니다.
 */
export const bikeImage: string | null = bike;
