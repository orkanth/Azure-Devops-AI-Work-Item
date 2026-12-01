
import { MigrationInterface, QueryRunner } from 'typeorm';

export class AddDocumentVersioning1804166008850 implements MigrationInterface {
  name = 'AddDocumentVersioning1804166008850';

  public async up(queryRunner: QueryRunner): Promise<void> {
    // Each existing document gets its own logical document group.
    await queryRunner.query(`
      ALTER TABLE "documents"
      ADD COLUMN "document_group_id" uuid NOT NULL DEFAULT gen_random_uuid()
    `);

    // Existing documents remain current.
    await queryRunner.query(`
      ALTER TABLE "documents"
      ADD COLUMN "is_current" boolean NOT NULL DEFAULT true
    `);

    // Link a new version to the version it replaces.
    await queryRunner.query(`
      ALTER TABLE "documents"
      ADD COLUMN "supersedes_document_id" uuid
    `);

    await queryRunner.query(`
      ALTER TABLE "documents"
      ADD CONSTRAINT "FK_documents_supersedes_document"
      FOREIGN KEY ("supersedes_document_id")
      REFERENCES "documents"("id")
      ON DELETE RESTRICT
    `);

    // Efficient version-group lookup.
    await queryRunner.query(`
      CREATE INDEX "IDX_documents_project_group"
      ON "documents" ("project_id", "document_group_id")
    `);

    // Prevent duplicate version numbers within a logical document.
    await queryRunner.query(`
      CREATE UNIQUE INDEX "UQ_documents_group_version"
      ON "documents" ("project_id", "document_group_id", "version")
    `);

    // Only one current version per logical document.
    await queryRunner.query(`
      CREATE UNIQUE INDEX "UQ_documents_one_current_version"
      ON "documents" ("project_id", "document_group_id")
      WHERE "is_current" = true
    `);

    // A version can only be superseded once.
    await queryRunner.query(`
      CREATE UNIQUE INDEX "UQ_documents_supersedes_document"
      ON "documents" ("supersedes_document_id")
      WHERE "supersedes_document_id" IS NOT NULL
    `);
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`
      DROP INDEX "UQ_documents_supersedes_document"
    `);

    await queryRunner.query(`
      DROP INDEX "UQ_documents_one_current_version"
    `);

    await queryRunner.query(`
      DROP INDEX "UQ_documents_group_version"
    `);

    await queryRunner.query(`
      DROP INDEX "IDX_documents_project_group"
    `);

    await queryRunner.query(`
      ALTER TABLE "documents"
      DROP CONSTRAINT "FK_documents_supersedes_document"
    `);

    await queryRunner.query(`
      ALTER TABLE "documents"
      DROP COLUMN "supersedes_document_id",
      DROP COLUMN "is_current",
      DROP COLUMN "document_group_id"
    `);
  }
}
