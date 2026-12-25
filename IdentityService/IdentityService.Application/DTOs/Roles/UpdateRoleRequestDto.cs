namespace IdentityService.Application.DTOs.Roles;

public class UpdateRoleRequestDto
{
    public string? Description { get; set; }
    public List<string> Permissions { get; set; } = new();
    /// <summary>Why, for the history of the role.</summary>
    public string? Reason { get; set; }
}
