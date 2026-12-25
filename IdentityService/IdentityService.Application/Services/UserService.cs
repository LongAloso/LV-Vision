using FluentValidation;
using IdentityService.Application.Common.Validation;
using IdentityService.Application.DTOs.Common;
using IdentityService.Application.DTOs.Users;
using IdentityService.Domain.Entities;
using IdentityService.Domain.Interfaces;

namespace IdentityService.Application.Services;

public class UserService
{
    private readonly IUserRepository _userRepository;
    private readonly IPasswordHasher _passwordHasher;
    private readonly IDepartmentRepository _departmentRepository;
    private readonly IUserDepartmentRepository _userDepartmentRepository;
    private readonly IPermissionRepository _permissionRepository;
    private readonly IRefreshTokenRepository _refreshTokenRepository;
    private readonly AccountHistory _history;
    private readonly IValidator<CreateUserRequestDto> _createValidator;
    private readonly IValidator<UpdateUserRequestDto> _updateValidator;

    public UserService(
        IUserRepository userRepository,
        IPasswordHasher passwordHasher,
        IDepartmentRepository departmentRepository,
        IUserDepartmentRepository userDepartmentRepository,
        IPermissionRepository permissionRepository,
        IRefreshTokenRepository refreshTokenRepository,
        AccountHistory history,
        IValidator<CreateUserRequestDto> createValidator,
        IValidator<UpdateUserRequestDto> updateValidator)
    {
        _userRepository = userRepository;
        _passwordHasher = passwordHasher;
        _departmentRepository = departmentRepository;
        _userDepartmentRepository = userDepartmentRepository;
        _permissionRepository = permissionRepository;
        _refreshTokenRepository = refreshTokenRepository;
        _history = history;
        _createValidator = createValidator;
        _updateValidator = updateValidator;
    }

    public async Task<PagedResult<UserDto>> GetPagedAsync(PagedQuery query, CancellationToken ct = default)
    {
        query.Normalize();

        var (items, total) = await _userRepository.SearchAsync(
            query.Search,
            query.SortBy,
            sortDesc: query.SortDirection == "desc",
            page: query.Page,
            pageSize: query.PageSize,
            cancellationToken: ct);

        return new PagedResult<UserDto>
        {
            Page = query.Page,
            PageSize = query.PageSize,
            TotalItems = total,
            Items = items.Select(MapToDto).ToList()
        };
    }

    public async Task<UserDto?> GetByIdAsync(string id, CancellationToken cancellationToken = default)
    {
        var user = await _userRepository.GetByIdAsync(id, cancellationToken);
        return user is null ? null : MapToDto(user);
    }

    public async Task<UserDto> CreateAsync(CreateUserRequestDto request, string? actorUserId = null, CancellationToken cancellationToken = default)
    {
        await _createValidator.ValidateAndThrowAsync(request, cancellationToken);
        if (await _userRepository.GetByUserNameAsync(request.UserName, cancellationToken) is not null)
            throw new InvalidOperationException("Tên đăng nhập này đã có người dùng.");
        await RequireFreeEmailAsync(request.Email, null, cancellationToken);

        var user = new User
        {
            Id = Guid.NewGuid().ToString("N"),
            UserName = request.UserName,
            FullName = request.FullName,
            Email = request.Email,
            PasswordHash = _passwordHasher.HashPassword(request.Password),
            Roles = request.Roles,
            Departments = request.Departments,
            DisplayDefault = true,
            MeasurementDisplayMode = 0,
            IsActive = true,
            MustChangePassword = true,
            PasswordChangedAtUtc = DateTimeOffset.UtcNow,
            PhoneNumber = request.PhoneNumber,
            ProfileImageUrl = request.ProfileImageUrl,
            AuthzVersion = 1
        };

        await _userRepository.CreateAsync(user, cancellationToken);
        await AssignDepartmentsInternalAsync(user.Id, request.Departments, cancellationToken);

        var saved = await _userRepository.GetByIdAsync(user.Id, cancellationToken) ?? user;
        await _history.RecordUserAsync(saved, actorUserId, "created", cancellationToken,
            fields: AccountHistory.Set("roles", [], saved.Roles));
        return MapToDto(saved);
    }

    public async Task<UserDto?> UpdateAsync(string id, UpdateUserRequestDto request, string? actorUserId = null, CancellationToken cancellationToken = default)
    {
        await _updateValidator.ValidateAndThrowAsync(request, cancellationToken);

        var user = await _userRepository.GetByIdAsync(id, cancellationToken);
        if (user is null) return null;

        var isSelf = IsSameUser(actorUserId, user.Id);
        if (isSelf && !request.IsActive)
            throw new InvalidOperationException("Bạn không thể tự khóa tài khoản của mình.");
        await RequireFreeEmailAsync(request.Email, user.Id, cancellationToken);
        var directPermissions = isSelf || request.DirectPermissions is null
            ? user.DirectPermissions
            : await KnownPermissionsAsync(request.DirectPermissions, cancellationToken);

        // A locked account, or one whose password was reset by someone else, must not stay signed in.
        var endSession = !isSelf && (user.IsActive && !request.IsActive || !string.IsNullOrWhiteSpace(request.Password));
        if (endSession)
            user.ActiveSessionId = null;

        var oldRoles = (user.Roles ?? new List<string>()).ToList();
        var oldDepartments = (user.Departments ?? new List<string>()).ToList();
        var oldPermissions = user.DirectPermissions.ToList();
        var (oldName, oldEmail, oldPhone, wasActive) = (user.FullName, user.Email, user.PhoneNumber, user.IsActive);

        user.FullName = request.FullName;
        user.Email = request.Email;
        user.IsActive = request.IsActive;
        if (!isSelf)
        {
            user.Roles = request.Roles;
            user.DirectPermissions = directPermissions;
        }
        user.DisplayDefault = request.DisplayDefault ?? user.DisplayDefault;
        user.MeasurementType = request.MeasurementType ?? user.MeasurementType;
        user.MeasurementDisplayMode = request.MeasurementDisplayMode ?? user.MeasurementDisplayMode;
        user.PhoneNumber = request.PhoneNumber;
        user.ProfileImageUrl = request.ProfileImageUrl;

        if (!string.IsNullOrWhiteSpace(request.Password))
        {
            if (string.Equals(request.Password, user.UserName, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Password must not match the username.");

            user.PasswordHash = _passwordHasher.HashPassword(request.Password);
            user.PasswordChangedAtUtc = DateTimeOffset.UtcNow;
            user.AccessFailedCount = 0;
            user.LockoutEnabled = false;
            user.LockoutEndUtc = null;
            user.MustChangePassword = !string.IsNullOrWhiteSpace(actorUserId)
                && !isSelf;
        }

        await _userRepository.UpdateAsync(user, cancellationToken);

        if (!isSelf)
        {
            await AssignDepartmentsInternalAsync(user.Id, request.Departments, cancellationToken);
        }

        var rolesChanged = !isSelf && !oldRoles.SequenceEqual(request.Roles ?? new List<string>(), StringComparer.OrdinalIgnoreCase);
        var departmentsChanged = !isSelf && !oldDepartments.SequenceEqual(request.Departments ?? new List<string>(), StringComparer.OrdinalIgnoreCase);

        var permissionsChanged = AccountHistory.Set("permissions", oldPermissions, directPermissions);

        if (rolesChanged || departmentsChanged || permissionsChanged is not null || endSession)
        {
            await _userRepository.IncrementAuthzVersionAsync(user.Id, cancellationToken);
        }
        if (endSession)
            await _refreshTokenRepository.RevokeByUserIdAsync(user.Id, DateTimeOffset.UtcNow, null, cancellationToken);

        var saved = await _userRepository.GetByIdAsync(user.Id, cancellationToken) ?? user;
        FieldChange?[] changes =
        [
            AccountHistory.Text("fullName", oldName, saved.FullName),
            AccountHistory.Text("email", oldEmail, saved.Email),
            AccountHistory.Text("phoneNumber", oldPhone, saved.PhoneNumber),
            AccountHistory.Set("roles", oldRoles, saved.Roles),
            permissionsChanged,
            string.IsNullOrWhiteSpace(request.Password) ? null : AccountHistory.Password
        ];
        if (wasActive != saved.IsActive || changes.Any(change => change is not null))
            await _history.RecordUserAsync(saved, actorUserId,
                wasActive == saved.IsActive ? "updated" : saved.IsActive ? "unlocked" : "locked",
                cancellationToken, request.Reason, changes);
        return MapToDto(saved);
    }

    /// <summary>Signs someone out on every device. They can sign in again with the same password.</summary>
    public async Task<bool> SignOutAsync(string id, string? actorUserId, CancellationToken cancellationToken = default)
    {
        var user = await _userRepository.GetByIdAsync(id, cancellationToken);
        if (user is null) return false;
        if (IsSameUser(actorUserId, user.Id))
            throw new InvalidOperationException("Hãy tự đăng xuất ở menu tên của bạn.");

        await _userRepository.UpdateActiveSessionAsync(user.Id, null, user.LastLoginAtUtc, cancellationToken);
        await _refreshTokenRepository.RevokeByUserIdAsync(user.Id, DateTimeOffset.UtcNow, null, cancellationToken);
        await _userRepository.IncrementAuthzVersionAsync(user.Id, cancellationToken);
        await _history.RecordUserAsync(user, actorUserId, "signed_out", cancellationToken);
        return true;
    }

    private async Task<List<string>> KnownPermissionsAsync(IEnumerable<string> names, CancellationToken ct)
    {
        var wanted = names.Distinct(StringComparer.OrdinalIgnoreCase).ToList();
        foreach (var name in wanted)
            if (await _permissionRepository.GetByNameAsync(name, ct) is null)
                throw new InvalidOperationException($"Permission '{name}' does not exist.");
        return wanted;
    }

    private async Task AssignDepartmentsInternalAsync(string userId, List<string> departmentIds, CancellationToken ct)
    {
        if (departmentIds == null || departmentIds.Count == 0)
        {
            await _userDepartmentRepository.RemoveAllForUserAsync(userId, ct);
            return;
        }

        var allDeps = await _departmentRepository.GetAllAsync(ct);
        var valid = new HashSet<string>(allDeps.Select(d => d.Id), StringComparer.OrdinalIgnoreCase);

        var normalized = departmentIds
            .Where(id => !string.IsNullOrWhiteSpace(id))
            .Select(id => id.Trim())
            .Where(id => valid.Contains(id))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToList();

        if (normalized.Count == 0)
        {
            await _userDepartmentRepository.RemoveAllForUserAsync(userId, ct);
            return;
        }

        var input = normalized
            .Select((deptId, idx) => (DepartmentId: deptId, IsPrimary: idx == 0))
            .ToList()
            .AsReadOnly();

        await _userDepartmentRepository.AssignDepartmentsAsync(userId, input, ct);
    }

    public async Task<bool> DeleteAsync(string id, string? actorUserId = null, CancellationToken cancellationToken = default)
    {
        var user = await _userRepository.GetByIdAsync(id, cancellationToken);
        if (user is null) return false;
        if (IsSameUser(actorUserId, user.Id))
            throw new InvalidOperationException("Bạn không thể tự xóa tài khoản của mình.");

        await _userRepository.DeleteAsync(id, cancellationToken);
        await _history.RecordUserAsync(user, actorUserId, "deleted", cancellationToken);
        return true;
    }

    public async Task<IReadOnlyList<UserLookupDto>> GetUserLookupsAsync(CancellationToken ct = default)
    {
        var users = await _userRepository.GetBasicUsersAsync(ct);
        return users.Select(u => new UserLookupDto
        {
            Id = u.Id,
            UserName = u.UserName,
            FullName = u.FullName
        }).ToList();
    }

    /// <summary>The same id may be written with or without dashes.</summary>
    private static bool IsSameUser(string? actorUserId, string userId) =>
        Guid.TryParse(actorUserId, out var actor) && Guid.TryParse(userId, out var user)
            ? actor == user
            : string.Equals(actorUserId, userId, StringComparison.OrdinalIgnoreCase);

    private async Task RequireFreeEmailAsync(string email, string? ownerId, CancellationToken ct)
    {
        var known = await _userRepository.GetByEmailAsync(email, ct);
        if (known is not null && !IsSameUser(ownerId, known.Id))
            throw new InvalidOperationException("Email này đã có người dùng.");
    }

    private static UserDto MapToDto(User user) => new()
    {
        Id = user.Id,
        UserName = user.UserName,
        FullName = user.FullName,
        Email = user.Email,
        DisplayDefault = user.DisplayDefault,
        MeasurementType = user.MeasurementType,
        MeasurementDisplayMode = user.MeasurementDisplayMode,
        PhoneNumber = user.PhoneNumber,
        ProfileImageUrl = user.ProfileImageUrl,
        IsActive = user.IsActive,
        Roles = user.Roles,
        RoleIds = user.RoleIds,
        Departments = user.Departments,
        DirectPermissions = user.DirectPermissions,
        AuthzVersion = user.AuthzVersion,
        MustChangePassword = user.MustChangePassword,
        PasswordChangedAtUtc = user.PasswordChangedAtUtc,
        LastLoginAtUtc = user.LastLoginAtUtc,
        CreatedAtUtc = user.CreatedAtUtc
    };
}
