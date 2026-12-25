namespace IdentityService.Domain.Entities;

/// <summary>One line in the history of an account or a role: who changed what, when and why.</summary>
public class AccountChange
{
    public const string UserTarget = "user";
    public const string RoleTarget = "role";

    public string Id { get; set; } = default!;
    public DateTimeOffset AtUtc { get; set; }
    public string? ActorId { get; set; }
    public string ActorName { get; set; } = "";
    public string TargetType { get; set; } = default!;
    public string TargetId { get; set; } = default!;
    /// <summary>Kept here because the account or role itself may be deleted later.</summary>
    public string TargetName { get; set; } = "";
    public string Action { get; set; } = default!;
    public string? Reason { get; set; }
    public List<FieldChange> Fields { get; set; } = new();
}

/// <summary>What a field lost and gained. A password is named without its values.</summary>
public record FieldChange(string Field, List<string> Removed, List<string> Added);
