export interface Account {
  id: string; userName: string; fullName: string; email: string; phoneNumber: string | null;
  isActive: boolean; roles: string[]; departments: string[];
  /** Given to this person alone, on top of the roles. */
  directPermissions: string[];
  mustChangePassword: boolean; passwordChangedAtUtc: string | null; lastLoginAtUtc: string | null; createdAtUtc: string;
}
export interface Role { id: string; name: string; description: string | null; permissions: string[] }
export interface Change {
  id: string; atUtc: string; actorName: string; action: string; reason: string | null;
  fields: { field: string; removed: string[]; added: string[] }[];
}
