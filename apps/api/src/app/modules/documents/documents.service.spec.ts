import { BadRequestException, ConflictException } from '@nestjs/common';
import { DataSource, Repository } from 'typeorm';

import { DocumentsService } from './documents.service';
import { DocumentEntity, DocumentStatus } from './entities/document.entity';
import { DocumentIngestionJobEntity } from './entities/document-ingestion-job.entity';
import { DocumentStorageProvider } from './storage/document-storage.provider';
import { ConfigService } from '@nestjs/config';

describe('DocumentsService - document versioning', () => {
  let service: DocumentsService;

  let documents: Map<string, DocumentEntity>;

  const createDocument = (
    overrides: Partial<DocumentEntity> = {},
  ): DocumentEntity =>
    ({
      id: 'document-v1',
      projectId: 'AzureDevOpsAI',
      fileName: 'Aasritha.docx',
      documentType: 'TTD',
      description: 'User Management document',
      storageProvider: 'local',
      storageKey: 'documents/Aasritha.docx',
      contentType:
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      sizeBytes: 1024,
      checksum: 'checksum-v1',
      version: 1,
      status: DocumentStatus.INDEXED,
      uploadedAt: new Date(),
      updatedAt: new Date(),
      indexedAt: new Date(),
      documentGroupId: 'group-1',
      isCurrent: true,
      supersedesDocumentId: null,
      ...overrides,
    }) as DocumentEntity;

  const documentsRepository = {
    findOne: jest.fn(),
    count: jest.fn(),
    createQueryBuilder: jest.fn(),
    save: jest.fn(),
    find: jest.fn(async ({ where }) =>
      Array.from(documents.values())
        .filter(
          (doc) =>
            doc.projectId === where.projectId &&
            doc.documentGroupId === where.documentGroupId,
        )
        .sort((a, b) => a.version - b.version),
    ),
  };

  const ingestionJobsRepository = {};

  const manager = {
    getRepository: jest.fn((entity: unknown) => {
      if (entity === DocumentEntity) {
        return documentsRepository;
      }

      return {};
    }),
  };

  const dataSource = {
    transaction: jest.fn(async (callback: (manager: any) => Promise<any>) =>
      callback(manager),
    ),
  };

  const storageProvider = {};

  const configService = {};

  beforeEach(() => {
    jest.clearAllMocks();

    documents = new Map();

    documentsRepository.findOne.mockImplementation(
      async ({ where }: { where: { id: string } }) =>
        documents.get(where.id) ?? null,
    );

    documentsRepository.count.mockResolvedValue(1);

    documentsRepository.save.mockImplementation(
      async (document: DocumentEntity) => {
        documents.set(document.id, document);
        return document;
      },
    );

    documentsRepository.createQueryBuilder.mockReturnValue({
      select: jest.fn().mockReturnThis(),
      where: jest.fn().mockReturnThis(),
      getRawOne: jest.fn().mockResolvedValue({ maxVersion: '1' }),
    });

    service = new DocumentsService(
      storageProvider as unknown as DocumentStorageProvider,
      documentsRepository as unknown as Repository<DocumentEntity>,
      ingestionJobsRepository as unknown as Repository<DocumentIngestionJobEntity>,
      dataSource as unknown as DataSource,
      configService as ConfigService,
    );
  });

  describe('linkExistingDocumentAsVersion', () => {
    it('should successfully link an existing indexed document', async () => {
      const currentDocument = createDocument({
        id: 'document-v1',
        fileName: 'Aasritha.docx',
        version: 1,
        isCurrent: true,
        documentGroupId: 'group-1',
      });

      const existingDocument = createDocument({
        id: 'document-v2',
        fileName: 'Aasritha1.docx',
        version: 1,
        isCurrent: true,
        documentGroupId: 'group-2',
      });

      documents.set(currentDocument.id, currentDocument);
      documents.set(existingDocument.id, existingDocument);

      const result = await service.linkExistingDocumentAsVersion(
        currentDocument.id,
        existingDocument.id,
      );

      expect(result.documentId).toBe('document-v2');
      expect(result.version).toBe(2);
      expect(result.isCurrent).toBe(false);
      expect(result.supersedesDocumentId).toBe('document-v1');

      expect(existingDocument.documentGroupId).toBe('group-1');
      expect(existingDocument.version).toBe(2);
      expect(existingDocument.isCurrent).toBe(false);
      expect(existingDocument.supersedesDocumentId).toBe('document-v1');

      expect(documentsRepository.save).toHaveBeenCalledWith(existingDocument);
    });

    it('should reject linking documents from different projects', async () => {
      const currentDocument = createDocument({
        id: 'document-v1',
      });

      const existingDocument = createDocument({
        id: 'document-v2',
        projectId: 'AnotherProject',
      });

      documents.set(currentDocument.id, currentDocument);
      documents.set(existingDocument.id, existingDocument);

      await expect(
        service.linkExistingDocumentAsVersion(
          currentDocument.id,
          existingDocument.id,
        ),
      ).rejects.toThrow(BadRequestException);

      expect(documentsRepository.save).not.toHaveBeenCalled();
    });

    it('should reject linking a document that already belongs to a version history', async () => {
      const currentDocument = createDocument({
        id: 'document-v1',
      });

      const existingDocument = createDocument({
        id: 'document-v2',
        supersedesDocumentId: 'another-document',
      });

      documents.set(currentDocument.id, currentDocument);
      documents.set(existingDocument.id, existingDocument);

      await expect(
        service.linkExistingDocumentAsVersion(
          currentDocument.id,
          existingDocument.id,
        ),
      ).rejects.toThrow(ConflictException);

      expect(documentsRepository.save).not.toHaveBeenCalled();
    });

    it('should reject linking a document that is not indexed', async () => {
      const currentDocument = createDocument({
        id: 'document-v1',
      });

      const existingDocument = createDocument({
        id: 'document-v2',
        status: DocumentStatus.PROCESSING,
      });

      documents.set(currentDocument.id, currentDocument);
      documents.set(existingDocument.id, existingDocument);

      await expect(
        service.linkExistingDocumentAsVersion(
          currentDocument.id,
          existingDocument.id,
        ),
      ).rejects.toThrow(ConflictException);

      expect(documentsRepository.save).not.toHaveBeenCalled();
    });
  });

  describe('activateDocumentVersion', () => {
    const addVersionPair = () => {
      const previousVersion = createDocument({
        id: 'document-v1',
        fileName: 'Aasritha.docx',
        version: 1,
        isCurrent: true,
        documentGroupId: 'group-1',
      });

      const newVersion = createDocument({
        id: 'document-v2',
        fileName: 'Aasritha1.docx',
        version: 2,
        isCurrent: false,
        documentGroupId: 'group-1',
        supersedesDocumentId: 'document-v1',
      });

      documents.set(previousVersion.id, previousVersion);
      documents.set(newVersion.id, newVersion);

      return { previousVersion, newVersion };
    };

    it('should successfully activate an indexed new version', async () => {
      const { previousVersion, newVersion } = addVersionPair();

      const result = await service.activateDocumentVersion(newVersion.id);

      expect(result.documentId).toBe('document-v2');
      expect(result.version).toBe(2);
      expect(result.isCurrent).toBe(true);

      expect(previousVersion.isCurrent).toBe(false);
      expect(newVersion.isCurrent).toBe(true);

      expect(documentsRepository.save).toHaveBeenCalledTimes(1);
    });

    it('should reject activation when the new version is not indexed', async () => {
      const { previousVersion, newVersion } = addVersionPair();

      newVersion.status = DocumentStatus.PROCESSING;

      await expect(
        service.activateDocumentVersion(newVersion.id),
      ).rejects.toThrow(ConflictException);

      expect(previousVersion.isCurrent).toBe(true);
      expect(newVersion.isCurrent).toBe(false);

      expect(documentsRepository.save).not.toHaveBeenCalled();
    });

    it('should activate an indexed version when the previous version is no longer current', async () => {
      const previousVersion = createDocument({
        id: 'document-v1',
        version: 1,
        documentGroupId: 'group-1',
        isCurrent: false,
        status: DocumentStatus.INDEXED,
      });

      const newVersion = createDocument({
        id: 'document-v2',
        version: 2,
        documentGroupId: 'group-1',
        isCurrent: false,
        status: DocumentStatus.INDEXED,
        supersedesDocumentId: 'document-v1',
      });

      documents.set(previousVersion.id, previousVersion);
      documents.set(newVersion.id, newVersion);

      const result = await service.activateDocumentVersion(newVersion.id);

      expect(result.isCurrent).toBe(true);
      expect(previousVersion.isCurrent).toBe(false);
      expect(newVersion.isCurrent).toBe(true);
    });

    it('should not affect documents belonging to another group', async () => {
      const previousVersion = createDocument({
        id: 'document-v1',
        version: 1,
        documentGroupId: 'group-1',
        isCurrent: true,
        status: DocumentStatus.INDEXED,
      });

      const newVersion = createDocument({
        id: 'document-v2',
        version: 2,
        documentGroupId: 'group-1',
        isCurrent: false,
        status: DocumentStatus.INDEXED,
        supersedesDocumentId: 'document-v1',
      });

      const otherGroupDocument = createDocument({
        id: 'document-other',
        version: 1,
        documentGroupId: 'different-group',
        isCurrent: true,
        status: DocumentStatus.INDEXED,
      });

      documents.set(previousVersion.id, previousVersion);
      documents.set(newVersion.id, newVersion);
      documents.set(otherGroupDocument.id, otherGroupDocument);

      const result = await service.activateDocumentVersion(newVersion.id);

      expect(result.isCurrent).toBe(true);
      expect(newVersion.isCurrent).toBe(true);
      expect(previousVersion.isCurrent).toBe(false);
      expect(otherGroupDocument.isCurrent).toBe(true);
    });
    it('should leave the previous version current when activation fails', async () => {
      const { previousVersion, newVersion } = addVersionPair();

      newVersion.status = DocumentStatus.FAILED;

      await expect(
        service.activateDocumentVersion(newVersion.id),
      ).rejects.toThrow(ConflictException);

      expect(previousVersion.isCurrent).toBe(true);
      expect(newVersion.isCurrent).toBe(false);
      expect(documentsRepository.save).not.toHaveBeenCalled();
    });
  });
});
