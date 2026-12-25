using IdentityService.Domain.Entities;
using IdentityService.Domain.Interfaces;

namespace IdentityService.Application.Services;

/// <summary>Writes and reads the history shown next to an account or a role.</summary>
public class AccountHistory
{
    private const int Shown = 100;
    private readonly IAccountChangeRepository _changes;
    private readonly IUserRepository _users;

    public AccountHistory(IAccountChangeRepository changes, IUserRepository users)
    {
        _changes = changes;
        _users = users;
    }

    public Task<IReadOnlyList<AccountChange>> ListAsync(string targetType, string targetId, CancellationToken ct = default) =>
        _changes.ListAsync(targetType, targetId, Shown, ct);

    public Task RecordUserAsync(User user, string? actorUserId, string action, CancellationToken ct, string? reason = null, params FieldChange?[] fields) =>
        RecordAsync(AccountChange.UserTarget, user.Id, user.UserName, actorUserId, action, reason, fields, ct);

    public Task RecordRoleAsync(Role role, string? actorUserId, string action, CancellationToken ct, string? reason = null, params FieldChange?[] fields) =>
        RecordAsync(AccountChange.RoleTarget, role.Id, role.Name, actorUserId, action, reason, fields, ct);

    /// <summary>Null when both are the same.</summary>
    public static FieldChange? Text(string field, string? before, string? after)
    {
        before = before?.Trim() ?? "";
        after = after?.Trim() ?? "";
        return before == after ? null : new(field, before == "" ? [] : [before], after == "" ? [] : [after]);
    }

    public static FieldChange? Set(string field, IEnumerable<string> before, IEnumerable<string> after)
    {
        var removed = before.Except(after, StringComparer.OrdinalIgnoreCase).Order(StringComparer.OrdinalIgnoreCase).ToList();
        var added = after.Except(before, StringComparer.OrdinalIgnoreCase).Order(StringComparer.OrdinalIgnoreCase).ToList();
        return removed.Count + added.Count == 0 ? null : new(field, removed, added);
    }

    public static FieldChange Password { get; } = new("password", [], []);

    private async Task RecordAsync(string targetType, string targetId, string targetName, string? actorUserId,
        string action, string? reason, FieldChange?[] fields, CancellationToken ct)
    {
        var actor = actorUserId is null ? null : await _users.GetByIdAsync(actorUserId, ct);
        await _changes.AddAsync(new AccountChange
        {
            Id = Guid.NewGuid().ToString("N"),
            AtUtc = DateTimeOffset.UtcNow,
            ActorId = actorUserId,
            ActorName = actor?.UserName ?? "",
            TargetType = targetType,
            TargetId = targetId,
            TargetName = targetName,
            Action = action,
            Reason = string.IsNullOrWhiteSpace(reason) ? null : reason.Trim(),
            Fields = fields.OfType<FieldChange>().ToList()
        }, ct);
    }
}
