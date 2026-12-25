using System.ComponentModel.DataAnnotations.Schema;

namespace IdentityService.Infrastructure.Persistence.Entities;

/// <summary>A permission given to one person, on top of those of their roles.</summary>
[Table("user_permissions")]
public class UserPermissionEntity
{
    [Column("user_id")]
    public Guid UserId { get; set; }

    [Column("permission_id")]
    public Guid PermissionId { get; set; }

    public UserEntity User { get; set; } = default!;
    public PermissionEntity Permission { get; set; } = default!;
}
