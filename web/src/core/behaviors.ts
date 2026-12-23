/** What people read about each behaviour the detector knows. */
interface BehaviorText {
  /** Fits after "đã": how long it lasted when the alert was sent. */
  doing: string;
  /** Used by the detector when a zone has no seconds of its own. */
  seconds: number;
  /** Which part of the body decides whether someone is inside the zone. */
  drawing: string;
  /** Quick answer when the person was allowed. */
  allowed: string;
}
const texts: Record<string, BehaviorText> = {
  PERSON_SITTING: { doing: 'ngồi', seconds: 10, allowed: 'Được phép ngồi ở đây',
    drawing: 'Hệ thống xét vị trí hông của người ngồi. Hãy vẽ trùm cả chỗ ngồi, không chỉ sàn nhà.' },
  RESTRICTED_AREA: { doing: 'ở trong vùng', seconds: 3, allowed: 'Được phép vào đây',
    drawing: 'Hệ thống xét chỗ bàn chân chạm sàn. Hãy vẽ sát mặt sàn của khu cấm, đừng vẽ lên tường.' },
  FALL: { doing: 'nằm sau khi ngã', seconds: 3, allowed: 'Người đó vẫn ổn',
    drawing: 'Đang thử nghiệm, có thể bỏ sót. Hãy vẽ sát mặt sàn và chừa giường, ghế dài ra ngoài.' },
  LYING_MOTIONLESS: { doing: 'nằm im', seconds: 30, allowed: 'Được phép nằm nghỉ ở đây',
    drawing: 'Đang thử nghiệm, có thể bỏ sót. Hãy vẽ sát mặt sàn và chừa giường, ghế dài ra ngoài.' },
};
const other: BehaviorText = { doing: 'kéo dài', seconds: 10, drawing: '', allowed: 'Được phép' };
export const behaviorText = (code: string): BehaviorText => texts[code] || other;
