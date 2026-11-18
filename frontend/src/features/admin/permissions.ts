import type { Role } from '@/features/auth/session'

/** Quyền thực tế của từng vai trò, khớp với kiểm tra quyền ở backend
 *  (app/modules/auth/dependencies.py: AdminUser, TeacherUser, StudentUser, CurrentUser).
 *  Chỉ để hiển thị — vai trò cố định, không chỉnh trên giao diện. */
export interface Permission {
  code: string
  title: string
  detail: string
  roles: Role[]
}

export interface PermissionModule {
  key: string
  title: string
  permissions: Permission[]
}

export const PERMISSION_MODULES: PermissionModule[] = [
  {
    key: 'accounts',
    title: 'Tài khoản & định danh',
    permissions: [
      {
        code: 'account:create',
        title: 'Tạo tài khoản (từng người hoặc hàng loạt)',
        detail: 'Không có đăng ký công khai: chỉ Admin cấp tài khoản cho giảng viên, sinh viên.',
        roles: ['admin'],
      },
      {
        code: 'account:update',
        title: 'Sửa hồ sơ & cấp lại mật khẩu',
        detail: 'Đổi họ tên, ngành, mã định danh; sinh mật khẩu tạm mới.',
        roles: ['admin'],
      },
      {
        code: 'account:self',
        title: 'Xem hồ sơ & đổi mật khẩu của chính mình',
        detail: 'Mọi tài khoản đã đăng nhập.',
        roles: ['admin', 'teacher', 'student'],
      },
    ],
  },
  {
    key: 'rooms',
    title: 'Phòng luyện tập, phòng thi & đề',
    permissions: [
      {
        code: 'room:manage',
        title: 'Tạo / sửa phòng luyện tập và phòng thi',
        detail: 'Mã phòng, CSDL đầu vào, thời gian bắt đầu – kết thúc, thời lượng làm bài.',
        roles: ['admin', 'teacher'],
      },
      {
        code: 'question:manage',
        title: 'Soạn câu hỏi & đáp án SQL',
        detail: 'Hệ thống chạy đáp án của giảng viên để lấy kết quả chấm.',
        roles: ['admin', 'teacher'],
      },
      {
        code: 'room:join',
        title: 'Vào phòng & làm bài',
        detail: 'Phòng công khai, hoặc phòng riêng tư khi nhập đúng mã phòng.',
        roles: ['student'],
      },
    ],
  },
  {
    key: 'exam',
    title: 'Khảo thí & giám sát',
    permissions: [
      {
        code: 'exam:monitor',
        title: 'Giám sát thí sinh theo thời gian thực',
        detail: 'Chưa vào / đang làm / bị đánh dấu / đã nộp (WebSocket).',
        roles: ['admin', 'teacher'],
      },
      {
        code: 'exam:review',
        title: 'Thống kê kết quả & xem lại bài làm',
        detail: 'Xem chi tiết bài làm của sinh viên khi cần trao đổi.',
        roles: ['admin', 'teacher'],
      },
      {
        code: 'exam:score',
        title: 'Xem điểm bài làm của mình sau khi nộp',
        detail: 'Điểm ban đầu là số câu trả lời đúng.',
        roles: ['student'],
      },
      {
        code: 'exam:edit-submitted',
        title: 'Sửa bài đã nộp',
        detail: 'Không vai trò nào được sửa câu trả lời sau khi nộp — đảm bảo khách quan.',
        roles: [],
      },
    ],
  },
  {
    key: 'system',
    title: 'Giám sát toàn hệ thống',
    permissions: [
      {
        code: 'system:overview',
        title: 'Dashboard, phiên thi toàn trường, nhật ký vi phạm',
        detail: 'Theo dõi toàn bộ thông tin: tài khoản, phòng, lượt làm bài, bài nộp.',
        roles: ['admin'],
      },
      {
        code: 'review:theory',
        title: 'Ôn tập lý thuyết với câu hỏi do AI sinh',
        detail: 'Không tính điểm, không lưu kết quả.',
        roles: ['student'],
      },
    ],
  },
]

export const ROLE_INFO: Record<Role, { code: string; title: string; description: string }> = {
  admin: {
    code: 'ROLE_ADMIN',
    title: 'Quản trị hệ thống',
    description:
      'Cấp và quản lý tài khoản, theo dõi toàn bộ thông tin hệ thống; có toàn quyền như giảng viên.',
  },
  teacher: {
    code: 'ROLE_TEACHER',
    title: 'Giảng viên',
    description:
      'Tạo phòng luyện tập / phòng thi, câu hỏi và đáp án SQL; giám sát phòng thi và thống kê kết quả.',
  },
  student: {
    code: 'ROLE_STUDENT',
    title: 'Sinh viên',
    description:
      'Ôn tập lý thuyết, luyện tập SQL theo kịch bản và dự thi trong thời gian quy định.',
  },
}

export function permissionsOf(role: Role): Permission[] {
  return PERMISSION_MODULES.flatMap((module) => module.permissions).filter((p) =>
    p.roles.includes(role),
  )
}

export const TOTAL_PERMISSIONS = PERMISSION_MODULES.reduce(
  (sum, module) => sum + module.permissions.length,
  0,
)
