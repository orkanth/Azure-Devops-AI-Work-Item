
import { MigrationInterface, QueryRunner } from 'typeorm';

export class CreateUsersTable1765620000000
  implements MigrationInterface
{
  name = 'CreateUsersTable1765620000000';

  public async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`
      CREATE TABLE "users" (
        "id" SERIAL PRIMARY KEY,
        "name" VARCHAR(150) NOT NULL,
        "email" VARCHAR(180) NOT NULL UNIQUE,
        "password_hash" VARCHAR NOT NULL,
        "role" VARCHAR(20) NOT NULL DEFAULT 'user',
        "providers" TEXT[] NOT NULL DEFAULT '{}',
        "is_active" BOOLEAN NOT NULL DEFAULT true,
        "created_at" TIMESTAMP NOT NULL DEFAULT now(),
        "updated_at" TIMESTAMP NOT NULL DEFAULT now()
      );
    `);
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`DROP TABLE "users";`);
  }
}
