using IdentityService.Domain.Entities;

namespace IdentityService.Domain.Interfaces;

public interface IAccountChangeRepository
{
    Task AddAsync(AccountChange change, CancellationToken cancellationToken = default);
    /// <summary>Newest first.</summary>
    Task<IReadOnlyList<AccountChange>> ListAsync(string targetType, string targetId, int take, CancellationToken cancellationToken = default);
}
