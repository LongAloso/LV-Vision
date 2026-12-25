using FluentAssertions;
using FluentValidation;
using IdentityService.Application.DTOs.Roles;
using IdentityService.Application.DTOs.Users;
using IdentityService.Application.Services;
using IdentityService.Application.Validation;
using IdentityService.Domain.Entities;
using IdentityService.Domain.Interfaces;
using IdentityService.Domain.Security;
using Moq;
using Xunit;

namespace IdentityService.Tests;

/// <summary>Nobody can shut themselves, and so the last administrator, out of the system.</summary>
public class AccountRulesTests
{
    private const string Strong = "Fixture-pass-1"; // secret-scan:allow
    private static readonly string Me = Guid.NewGuid().ToString("D");
    private static readonly string Other = Guid.NewGuid().ToString("D");

    private readonly Mock<IUserRepository> _users = new();
    private readonly Mock<IRoleRepository> _roles = new();
    private readonly Mock<IPermissionRepository> _permissions = new();
    private readonly Mock<IRefreshTokenRepository> _refreshTokens = new();
    private readonly Mock<IAccountChangeRepository> _changes = new();
    private AccountChange? _recorded;

    public AccountRulesTests() => _changes.Setup(c => c.AddAsync(It.IsAny<AccountChange>(), default))
        .Callback((AccountChange change, CancellationToken _) => _recorded = change);

    private UserService Users()
    {
        var hasher = new Mock<IPasswordHasher>();
        hasher.Setup(h => h.HashPassword(It.IsAny<string>())).Returns("HASH");
        return new(_users.Object, hasher.Object, Mock.Of<IDepartmentRepository>(), Mock.Of<IUserDepartmentRepository>(),
            _permissions.Object, _refreshTokens.Object, new AccountHistory(_changes.Object, _users.Object),
            new CreateUserValidator(), new UpdateUserValidator());
    }

    private RoleService Roles()
    {
        _permissions.Setup(p => p.GetByNameAsync(It.IsAny<string>(), default)).ReturnsAsync(new Permission());
        return new(_roles.Object, _permissions.Object, _users.Object, new AccountHistory(_changes.Object, _users.Object), new CreateRoleValidator(), new UpdateRoleValidator());
    }

    private User Known(string id, params string[] roles)
    {
        var user = new User { Id = id, UserName = "u-" + id[..4], FullName = "Someone", Email = id[..4] + "@test.vn",
            IsActive = true, Roles = roles.ToList(), ActiveSessionId = Guid.NewGuid() };
        _users.Setup(r => r.GetByIdAsync(id, default)).ReturnsAsync(user);
        return user;
    }

    private Role KnownRole(string name, params string[] permissions)
    {
        var role = new Role { Id = Guid.NewGuid().ToString("D"), Name = name, Permissions = permissions.ToList() };
        _roles.Setup(r => r.GetByIdAsync(role.Id, default)).ReturnsAsync(role);
        return role;
    }

    private static UpdateUserRequestDto Change(User user, bool active = true, string? password = null) =>
        new() { FullName = user.FullName, Email = user.Email, IsActive = active, Roles = user.Roles.ToList(), Password = password };

    [Fact]
    public async Task A_weak_password_is_refused()
    {
        var create = () => Users().CreateAsync(new CreateUserRequestDto
            { UserName = "worker", FullName = "Worker", Email = "worker@test.vn", Password = "123" });
        await create.Should().ThrowAsync<ValidationException>();
        var user = Known(Other);
        var reset = () => Users().UpdateAsync(Other, Change(user, password: "123"), Me);
        await reset.Should().ThrowAsync<ValidationException>();
        _users.Verify(r => r.CreateAsync(It.IsAny<User>(), default), Times.Never);
        _users.Verify(r => r.UpdateAsync(It.IsAny<User>(), default), Times.Never);
    }

    [Fact]
    public async Task A_name_or_email_already_in_use_is_explained()
    {
        var known = Known(Other);
        _users.Setup(r => r.GetByUserNameAsync("worker", default)).ReturnsAsync(known);
        _users.Setup(r => r.GetByEmailAsync("taken@test.vn", default)).ReturnsAsync(known);
        foreach (var (name, email) in new[] { ("worker", "new@test.vn"), ("new", "taken@test.vn") })
        {
            var create = () => Users().CreateAsync(new CreateUserRequestDto
                { UserName = name, FullName = "Worker", Email = email, Password = Strong });
            await create.Should().ThrowAsync<InvalidOperationException>();
        }
        var me = Known(Me);
        var change = Change(me);
        change.Email = "taken@test.vn";
        var update = () => Users().UpdateAsync(Me, change, Me);
        await update.Should().ThrowAsync<InvalidOperationException>();
    }

    [Theory]
    [InlineData("D")]
    [InlineData("N")]
    public async Task Nobody_locks_or_deletes_themselves(string idFormat)
    {
        var user = Known(Me, "Admin");
        var actor = Guid.Parse(Me).ToString(idFormat);
        var lockSelf = () => Users().UpdateAsync(Me, Change(user, active: false), actor);
        await lockSelf.Should().ThrowAsync<InvalidOperationException>();
        var deleteSelf = () => Users().DeleteAsync(Me, actor);
        await deleteSelf.Should().ThrowAsync<InvalidOperationException>();
        _users.Verify(r => r.DeleteAsync(It.IsAny<string>(), default), Times.Never);

        var fewerRoles = Change(user);
        fewerRoles.Roles.Clear();
        await Users().UpdateAsync(Me, fewerRoles, actor);
        user.Roles.Should().Equal("Admin");
    }

    [Theory]
    [InlineData(false, null)]
    [InlineData(true, Strong)]
    public async Task Locking_or_a_new_password_ends_the_open_session(bool active, string? password)
    {
        var user = Known(Other);
        await Users().UpdateAsync(Other, Change(user, active, password), Me);
        user.IsActive.Should().Be(active);
        user.ActiveSessionId.Should().BeNull();
        _users.Verify(r => r.IncrementAuthzVersionAsync(Other, default), Times.Once);
        _refreshTokens.Verify(r => r.RevokeByUserIdAsync(Other, It.IsAny<DateTimeOffset>(), null, default), Times.Once);
    }

    [Fact]
    public async Task Signing_someone_out_keeps_the_account_and_its_last_sign_in()
    {
        var user = Known(Other);
        user.LastLoginAtUtc = DateTimeOffset.UtcNow;
        (await Users().SignOutAsync(Other, Me)).Should().BeTrue();
        _users.Verify(r => r.UpdateActiveSessionAsync(Other, null, user.LastLoginAtUtc, default), Times.Once);
        _users.Verify(r => r.IncrementAuthzVersionAsync(Other, default), Times.Once);
        _refreshTokens.Verify(r => r.RevokeByUserIdAsync(Other, It.IsAny<DateTimeOffset>(), null, default), Times.Once);
        _recorded!.Action.Should().Be("signed_out");
        var self = () => Users().SignOutAsync(Other, Other);
        await self.Should().ThrowAsync<InvalidOperationException>();
    }

    [Fact]
    public async Task A_permission_of_one_person_takes_effect_and_is_remembered()
    {
        var user = Known(Other, "Guard");
        _permissions.Setup(p => p.GetByNameAsync(SpcPermissions.Alerts.Manage, default)).ReturnsAsync(new Permission());
        var change = Change(user);
        change.DirectPermissions = [SpcPermissions.Alerts.Manage];
        change.Reason = " covers a shift ";
        await Users().UpdateAsync(Other, change, Me);
        user.DirectPermissions.Should().Equal(SpcPermissions.Alerts.Manage);
        _users.Verify(r => r.IncrementAuthzVersionAsync(Other, default), Times.Once);
        _recorded!.Reason.Should().Be("covers a shift");
        _recorded.Fields.Should().ContainSingle(f => f.Field == "permissions" && f.Added.Single() == SpcPermissions.Alerts.Manage);

        // An older screen that does not know these permissions leaves them alone.
        await Users().UpdateAsync(Other, Change(user), Me);
        user.DirectPermissions.Should().Equal(SpcPermissions.Alerts.Manage);
        change.DirectPermissions = ["No.Such"];
        var unknown = () => Users().UpdateAsync(Other, change, Me);
        await unknown.Should().ThrowAsync<InvalidOperationException>();
    }

    [Fact]
    public async Task Nobody_gives_themselves_a_permission()
    {
        var user = Known(Me, "Guard");
        var change = Change(user);
        change.DirectPermissions = [SpcPermissions.Users.Manage];
        await Users().UpdateAsync(Me, change, Me);
        user.DirectPermissions.Should().BeEmpty();
    }

    [Fact]
    public async Task The_history_never_holds_a_password()
    {
        var user = Known(Other);
        await Users().UpdateAsync(Other, Change(user, password: Strong), Me);
        _recorded!.Fields.Should().ContainSingle().Which.Should().BeEquivalentTo(AccountHistory.Password);
        System.Text.Json.JsonSerializer.Serialize(_recorded).Should().NotContain(Strong).And.NotContain("HASH");
    }

    [Fact]
    public async Task A_new_note_on_a_role_signs_nobody_out()
    {
        var role = KnownRole("Guard", SpcPermissions.Cameras.Read);
        await Roles().UpdateAsync(role.Id, new UpdateRoleRequestDto { Description = "Night", Permissions = { SpcPermissions.Cameras.Read } }, Me);
        _users.Verify(r => r.IncrementAuthzVersionForRoleAsync(role.Id, default), Times.Never);
        _recorded!.Fields.Should().ContainSingle(f => f.Field == "description");
        await Roles().UpdateAsync(role.Id, new UpdateRoleRequestDto { Description = "Night" }, Me);
        _users.Verify(r => r.IncrementAuthzVersionForRoleAsync(role.Id, default), Times.Once);
    }

    [Fact]
    public async Task An_ordinary_edit_keeps_the_session()
    {
        var user = Known(Other);
        _users.Setup(r => r.GetByEmailAsync(user.Email, default)).ReturnsAsync(user);
        await Users().UpdateAsync(Other, Change(user), Me);
        user.ActiveSessionId.Should().NotBeNull();
        _users.Verify(r => r.IncrementAuthzVersionAsync(Other, default), Times.Never);
    }

    [Fact]
    public async Task The_Admin_role_stays_as_it_is()
    {
        var admin = KnownRole("Admin", SpcPermissions.Users.Manage);
        var update = () => Roles().UpdateAsync(admin.Id, new UpdateRoleRequestDto());
        await update.Should().ThrowAsync<InvalidOperationException>();
        var delete = () => Roles().DeleteAsync(admin.Id);
        await delete.Should().ThrowAsync<InvalidOperationException>();
        _roles.Verify(r => r.DeleteAsync(It.IsAny<string>(), default), Times.Never);
    }

    [Theory]
    [InlineData(SpcPermissions.Users.Manage)]
    [InlineData(SpcPermissions.Roles.Manage)]
    public async Task Nobody_takes_account_management_from_their_own_role(string permission)
    {
        Known(Me, "Lead");
        var role = KnownRole("Lead", permission, SpcPermissions.Cameras.Read);
        var without = new UpdateRoleRequestDto { Permissions = { SpcPermissions.Cameras.Read } };
        var update = () => Roles().UpdateAsync(role.Id, without, Me);
        await update.Should().ThrowAsync<InvalidOperationException>();
        var delete = () => Roles().DeleteAsync(role.Id, Me);
        await delete.Should().ThrowAsync<InvalidOperationException>();

        // Other permissions, and roles of other people, may change.
        await Roles().UpdateAsync(role.Id, new UpdateRoleRequestDto { Permissions = { permission } }, Me);
        role.Permissions.Should().Equal(permission);
        Known(Other, "Guard");
        await Roles().UpdateAsync(role.Id, without, Other);
        role.Permissions.Should().Equal(SpcPermissions.Cameras.Read);
        (await Roles().DeleteAsync(role.Id, Me)).Should().BeTrue();
    }
}
