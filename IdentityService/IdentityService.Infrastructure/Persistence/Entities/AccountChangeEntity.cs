using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;

namespace IdentityService.Infrastructure.Persistence.Entities;

/// <summary>Not tied to the users and roles tables, so that the history outlives what it describes.</summary>
[Table("account_changes")]
public class AccountChangeEntity
{
    [Key]
    [Column("id")]
    public Guid Id { get; set; }

    [Column("at_utc")]
    public DateTimeOffset AtUtc { get; set; }

    [Column("actor_id")]
    public Guid? ActorId { get; set; }

    [Column("actor_name")]
    [MaxLength(100)]
    public string ActorName { get; set; } = default!;

    [Column("target_type")]
    [MaxLength(10)]
    public string TargetType { get; set; } = default!;

    [Column("target_id")]
    public Guid TargetId { get; set; }

    [Column("target_name")]
    [MaxLength(100)]
    public string TargetName { get; set; } = default!;

    [Column("action")]
    [MaxLength(30)]
    public string Action { get; set; } = default!;

    [Column("reason")]
    [MaxLength(300)]
    public string? Reason { get; set; }

    /// <summary>JSON list of FieldChange.</summary>
    [Column("fields")]
    public string Fields { get; set; } = "[]";
}
