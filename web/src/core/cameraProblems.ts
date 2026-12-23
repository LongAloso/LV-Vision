/** Words for the reasons the detection service gives when a camera cannot be opened. */
export type CameraProblem = 'wrong_credentials' | 'wrong_path' | 'unreachable' | 'unknown';

interface ProblemText { label: string; title: string; advice: string }

const texts: Record<CameraProblem, ProblemText> = {
  wrong_credentials: {
    label: 'Sai mật khẩu', title: 'Camera từ chối mật khẩu',
    advice: 'Hãy nhập lại tên đăng nhập và mật khẩu của camera, đúng từng chữ hoa, chữ thường.',
  },
  wrong_path: {
    label: 'Sai đường dẫn', title: 'Camera không có luồng hình này',
    advice: 'Địa chỉ và mật khẩu đã đúng, nhưng đường dẫn luồng sai. Hãy chọn lại hãng camera hoặc sửa đường dẫn.',
  },
  unreachable: {
    label: 'Không tìm thấy camera', title: 'Không tìm thấy camera trong mạng',
    advice: 'Kiểm tra camera có điện, cắm mạng và đúng địa chỉ IP. Router có thể đã cấp địa chỉ khác sau khi mất điện.',
  },
  unknown: {
    label: 'Không kết nối được', title: 'Chưa vào được camera',
    advice: 'Kiểm tra camera có điện, đúng địa chỉ IP, đúng mật khẩu và đã bật RTSP.',
  },
};

/** Reasons added to the service later must still show something useful. */
export const problemText = (problem?: string | null): ProblemText =>
  texts[problem as CameraProblem] ?? texts.unknown;

export function retryText(seconds?: number | null): string {
  if (seconds == null) return 'Hệ thống vẫn đang tự thử lại.';
  if (seconds < 5) return 'Hệ thống đang thử lại.';
  if (seconds < 60) return `Hệ thống tự thử lại sau ${seconds} giây.`;
  return `Hệ thống tự thử lại sau khoảng ${Math.round(seconds / 60)} phút, để camera không tự khóa.`;
}
