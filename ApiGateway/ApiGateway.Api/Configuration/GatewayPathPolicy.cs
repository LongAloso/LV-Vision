namespace ApiGateway.Api.Configuration;

public static class GatewayPathPolicy
{
    public static bool IsInternalConfigPath(PathString path) =>
        path.StartsWithSegments("/identityservice/config", StringComparison.OrdinalIgnoreCase) ||
        path.StartsWithSegments("/identityservice/api/config", StringComparison.OrdinalIgnoreCase);

    public static bool MayCarryModelFile(PathString path) =>
        path.StartsWithSegments("/modelservice/models", StringComparison.OrdinalIgnoreCase, out var rest)
        && rest.Value is null or "" or "/";
}
