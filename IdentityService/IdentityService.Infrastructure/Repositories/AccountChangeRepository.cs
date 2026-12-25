using System.Text.Json;
using IdentityService.Domain.Entities;
using IdentityService.Domain.Interfaces;
using IdentityService.Infrastructure.Persistence;
using IdentityService.Infrastructure.Persistence.Entities;
using Microsoft.EntityFrameworkCore;

namespace IdentityService.Infrastructure.Repositories;

public class AccountChangeRepository : IAccountChangeRepository
{
    private readonly IdentityDbContext _dbContext;

    public AccountChangeRepository(IdentityDbContext dbContext)
    {
        _dbContext = dbContext;
    }

    public async Task AddAsync(AccountChange change, CancellationToken cancellationToken = default)
    {
        _dbContext.AccountChanges.Add(new AccountChangeEntity
        {
            Id = Guid.Parse(change.Id),
            AtUtc = change.AtUtc,
            ActorId = Guid.TryParse(change.ActorId, out var actor) ? actor : null,
            ActorName = change.ActorName,
            TargetType = change.TargetType,
            TargetId = Guid.Parse(change.TargetId),
            TargetName = change.TargetName,
            Action = change.Action,
            Reason = change.Reason,
            Fields = JsonSerializer.Serialize(change.Fields)
        });
        await _dbContext.SaveChangesAsync(cancellationToken);
    }

    public async Task<IReadOnlyList<AccountChange>> ListAsync(string targetType, string targetId, int take, CancellationToken cancellationToken = default)
    {
        if (!Guid.TryParse(targetId, out var target)) return [];
        var rows = await _dbContext.AccountChanges.AsNoTracking()
            .Where(x => x.TargetType == targetType && x.TargetId == target)
            .OrderByDescending(x => x.AtUtc)
            .Take(take)
            .ToListAsync(cancellationToken);
        return rows.Select(x => new AccountChange
        {
            Id = x.Id.ToString("N"),
            AtUtc = x.AtUtc,
            ActorId = x.ActorId?.ToString("N"),
            ActorName = x.ActorName,
            TargetType = x.TargetType,
            TargetId = x.TargetId.ToString("N"),
            TargetName = x.TargetName,
            Action = x.Action,
            Reason = x.Reason,
            Fields = JsonSerializer.Deserialize<List<FieldChange>>(x.Fields) ?? []
        }).ToList();
    }
}
