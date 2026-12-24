export interface Account {
  id: string; userName: string; fullName: string; email: string; phoneNumber: string | null;
  isActive: boolean; roles: string[]; departments: string[];
}
export interface Role { id: string; name: string; description: string | null; permissions: string[] }
