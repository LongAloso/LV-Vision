using IdentityService.Infrastructure.Persistence;
using Microsoft.EntityFrameworkCore.Infrastructure;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace IdentityService.Infrastructure.Migrations
{
    /// <summary>Databases made before this one get the same tables from EnsureDevelopmentSchemaAsync in Program.cs.</summary>
    [DbContext(typeof(IdentityDbContext))]
    [Migration("20261225120000_AddUserPermissionsAndAccountChanges")]
    public partial class AddUserPermissionsAndAccountChanges : Migration
    {
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.CreateTable(
                name: "user_permissions",
                columns: table => new
                {
                    user_id = table.Column<Guid>(type: "uniqueidentifier", nullable: false),
                    permission_id = table.Column<Guid>(type: "uniqueidentifier", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_user_permissions", x => new { x.user_id, x.permission_id });
                    table.ForeignKey("FK_user_permissions_users_user_id", x => x.user_id, "users", "id", onDelete: ReferentialAction.Cascade);
                    table.ForeignKey("FK_user_permissions_permissions_permission_id", x => x.permission_id, "permissions", "id", onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "account_changes",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uniqueidentifier", nullable: false),
                    at_utc = table.Column<DateTimeOffset>(type: "datetimeoffset", nullable: false),
                    actor_id = table.Column<Guid>(type: "uniqueidentifier", nullable: true),
                    actor_name = table.Column<string>(type: "nvarchar(100)", maxLength: 100, nullable: false),
                    target_type = table.Column<string>(type: "nvarchar(10)", maxLength: 10, nullable: false),
                    target_id = table.Column<Guid>(type: "uniqueidentifier", nullable: false),
                    target_name = table.Column<string>(type: "nvarchar(100)", maxLength: 100, nullable: false),
                    action = table.Column<string>(type: "nvarchar(30)", maxLength: 30, nullable: false),
                    reason = table.Column<string>(type: "nvarchar(300)", maxLength: 300, nullable: true),
                    fields = table.Column<string>(type: "nvarchar(max)", nullable: false)
                },
                constraints: table => table.PrimaryKey("PK_account_changes", x => x.id));

            migrationBuilder.CreateIndex("IX_user_permissions_permission_id", "user_permissions", "permission_id");
            migrationBuilder.CreateIndex("IX_account_changes_target_type_target_id_at_utc", "account_changes",
                new[] { "target_type", "target_id", "at_utc" });
        }

        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable("account_changes");
            migrationBuilder.DropTable("user_permissions");
        }
    }
}
