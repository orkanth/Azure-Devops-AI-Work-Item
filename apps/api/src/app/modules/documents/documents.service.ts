import {
  BadGatewayException,
  BadRequestException,
  ConflictException,
  Inject,
  Injectable,
  InternalServerErrorException,
  Logger,
  NotFoundException,
  ServiceUnavailableException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { createHash, randomUUID } from 'node:crypto';
import { EntityManager, Repository, DataSource } from 'typeorm';

import { CreateDocumentDto } from './dto/create-document.dto';
import {
  DOCUMENT_STORAGE_PROVIDER,
  DocumentStorageProvider,
} from './storage/document-storage.provider';
import { DocumentEntity, DocumentStatus } from './entities/document.entity';
import {
  DocumentIngestionJobEntity,
  IngestionJobStatus,
} from './entities/document-ingestion-job.entity';
import { FindIngestionJobsDto } from './dto/find-ingestion-jobs.dto';
import { AskDocumentQuestionDto } from './dto/ask-document-question.dto';
import { ConfigService } from '@nestjs/config';

export interface DocumentSource {
  source: number;
  file_name: string;
  document_id: string;
  page_number: number | null;
  chunk_index: number;
  semantic_rank?: number | null;
  keyword_rank?: number | null;
  rrf_score?: number | null;
}

export interface AskDocumentQuestionResponse {
  answer: string;
  sources: DocumentSource[];
}

interface AiServiceResponse {
  status: string;
  data: AskDocumentQuestionResponse;
}
@Injectable()
export class DocumentsService {
  private readonly logger = new Logger(DocumentsService.name);

  constructor(
    @Inject(DOCUMENT_STORAGE_PROVIDER)
    private readonly storageProvider: DocumentStorageProvider,

    @InjectRepository(DocumentEntity)
    private readonly documentsRepository: Repository<DocumentEntity>,

    @InjectRepository(DocumentIngestionJobEntity)
    private readonly ingestionJobsRepository: Repository<DocumentIngestionJobEntity>,

    private readonly dataSource: DataSource,
    private readonly configService: ConfigService,
  ) {}

  async upload(file: Express.Multer.File, dto: CreateDocumentDto) {
    if (!file?.buffer) {
      throw new BadRequestException('Document file is required.');
    }

    // 1. Calculate the SHA-256 checksum.
    const checksum = createHash('sha256').update(file.buffer).digest('hex');

    // 2. Check for an existing document before saving the file.
    const existingDocument = await this.documentsRepository.findOne({
      where: {
        projectId: dto.projectId,
        checksum,
      },
    });

    if (existingDocument) {
      return this.toUploadResponse(existingDocument, true);
    }

    // 3. Save the physical document.
    const documentId = randomUUID();
    const storedDocument = await this.storageProvider.save(documentId, file);

    try {
      const result = await this.dataSource.transaction(async (manager) => {
        const repository = manager.getRepository(DocumentEntity);

        let version = 1;
        let documentGroupId: string = randomUUID();
        let supersedesDocumentId: string | null = null;
        let isCurrent = true;

        if (dto.previousDocumentId) {
          const previousDocument = await repository.findOne({
            where: { id: dto.previousDocumentId },
            lock: { mode: 'pessimistic_write' },
          });

          if (!previousDocument) {
            throw new NotFoundException('Previous document was not found.');
          }

          if (previousDocument.projectId !== dto.projectId) {
            throw new BadRequestException(
              'Previous document belongs to another project.',
            );
          }

          if (!previousDocument.isCurrent) {
            throw new ConflictException(
              'Only the current document version can receive a new revision.',
            );
          }

          if (previousDocument.status !== DocumentStatus.INDEXED) {
            throw new ConflictException(
              'The current document must be indexed before adding a revision.',
            );
          }

          const successor = await repository.findOne({
            where: { supersedesDocumentId: previousDocument.id },
          });

          if (successor) {
            throw new ConflictException(
              'A revision is already pending or exists for this version.',
            );
          }

          const versionResult = await repository
            .createQueryBuilder('document')
            .select('MAX(document.version)', 'maxVersion')
            .where('document.documentGroupId = :groupId', {
              groupId: previousDocument.documentGroupId,
            })
            .getRawOne<{ maxVersion: string | null }>();

          version = Number(versionResult?.maxVersion ?? 0) + 1;
          documentGroupId = previousDocument.documentGroupId;
          supersedesDocumentId = previousDocument.id;
          isCurrent = false;
        }

        const document = repository.create({
          id: documentId,
          projectId: dto.projectId,
          fileName: storedDocument.fileName,
          documentType: dto.documentType,
          description: dto.description ?? null,
          storageProvider: storedDocument.storageProvider,
          storageKey: storedDocument.storageKey,
          contentType: storedDocument.contentType,
          sizeBytes: storedDocument.sizeBytes,
          checksum,
          version,
          documentGroupId,
          supersedesDocumentId,
          isCurrent,
          status: DocumentStatus.UPLOADED,
        });

        const savedDocument = await repository.save(document);

        const ingestionJob = await this.createIngestionJob(
          savedDocument.id,
          manager,
        );

        return { savedDocument, ingestionJob };
      });

      return {
        ...this.toUploadResponse(result.savedDocument),
        version: result.savedDocument.version,
        documentGroupId: result.savedDocument.documentGroupId,
        isCurrent: result.savedDocument.isCurrent,
        supersedesDocumentId: result.savedDocument.supersedesDocumentId,
        ingestionJob: {
          id: result.ingestionJob.id,
          status: result.ingestionJob.status,
        },
      };
    } catch (error) {
      try {
        await this.storageProvider.delete(storedDocument.storageKey);
      } catch (cleanupError) {
        this.logger.error(
          `Could not clean up stored document ${documentId}`,
          cleanupError instanceof Error
            ? cleanupError.stack
            : String(cleanupError),
        );
      }

      if (
        error instanceof BadRequestException ||
        error instanceof ConflictException ||
        error instanceof NotFoundException
      ) {
        throw error;
      }

      // Keep your existing duplicate-check and database-error handling here.
      throw new InternalServerErrorException(
        'Document metadata could not be saved.',
      );
    }
  }

  private toUploadResponse(document: DocumentEntity, duplicate = false) {
    return {
      documentId: document.id,
      fileName: document.fileName,
      fileSize: document.sizeBytes,
      projectId: document.projectId,
      documentType: document.documentType,
      description: document.description,
      storageProvider: document.storageProvider,
      storageKey: document.storageKey,
      checksum: document.checksum,
      status: document.status,
      uploadedAt: document.uploadedAt,
      duplicate,
      ...(duplicate
        ? { message: 'This document has already been uploaded.' }
        : {}),
    };
  }

  async findById(documentId: string) {
    const document = await this.documentsRepository.findOne({
      where: {
        id: documentId,
      },
    });

    if (!document) {
      throw new NotFoundException(
        `Document with ID ${documentId} was not found.`,
      );
    }

    return {
      documentId: document.id,
      fileName: document.fileName,
      projectId: document.projectId,
      documentType: document.documentType,
      description: document.description,
      contentType: document.contentType,
      fileSize: document.sizeBytes,
      checksum: document.checksum,
      status: document.status,
      uploadedAt: document.uploadedAt,
      indexedAt: document.indexedAt,
    };
  }

  async findByProjectId(projectId: string) {
    if (!projectId?.trim()) {
      throw new BadRequestException('Project ID is required.');
    }

    const documents = await this.documentsRepository.find({
      where: {
        projectId: projectId.trim(),
      },
      order: {
        uploadedAt: 'DESC',
      },
    });

    return documents.map((document) => ({
      documentId: document.id,
      fileName: document.fileName,
      projectId: document.projectId,
      documentType: document.documentType,
      description: document.description,
      fileSize: document.sizeBytes,
      version: document.version,
      status: document.status,
      isCurrent: document.isCurrent,
      documentGroupId: document.documentGroupId,
      supersedesDocumentId: document.supersedesDocumentId,
      uploadedAt: document.uploadedAt,
      indexedAt: document.indexedAt,
    }));
  }

  async linkExistingDocumentAsVersion(
    currentDocumentId: string,
    existingDocumentId: string,
  ) {
    if (currentDocumentId === existingDocumentId) {
      throw new BadRequestException(
        'A document cannot be linked as its own version.',
      );
    }

    return this.dataSource.transaction(async (manager) => {
      const repository = manager.getRepository(DocumentEntity);

      // Lock both documents to prevent concurrent version changes.
      const sortedIds = [currentDocumentId, existingDocumentId].sort();

      const lockedDocuments = new Map<string, DocumentEntity>();

      for (const id of sortedIds) {
        const document = await repository.findOne({
          where: { id },
          lock: { mode: 'pessimistic_write' },
        });

        if (document) {
          lockedDocuments.set(id, document);
        }
      }

      const currentDocument = lockedDocuments.get(currentDocumentId);
      const existingDocument = lockedDocuments.get(existingDocumentId);

      if (!currentDocument || !existingDocument) {
        throw new NotFoundException('One or both documents were not found.');
      }

      // Both documents must belong to the same project.
      if (currentDocument.projectId !== existingDocument.projectId) {
        throw new BadRequestException(
          'Documents from different projects cannot be linked.',
        );
      }

      // The selected original must be the current version.
      if (!currentDocument.isCurrent) {
        throw new ConflictException(
          'The selected original document is not the current version.',
        );
      }

      // The existing document must be successfully indexed.
      if (
        existingDocument.status !== DocumentStatus.INDEXED ||
        !existingDocument.isCurrent
      ) {
        throw new ConflictException(
          'Only an indexed, current document can be linked.',
        );
      }

      // Only standalone documents can be moved into another version group.
      if (existingDocument.supersedesDocumentId) {
        throw new ConflictException(
          'The selected document already belongs to a version history.',
        );
      }

      const existingGroupDocuments = await repository.count({
        where: {
          documentGroupId: existingDocument.documentGroupId,
        },
      });

      if (existingGroupDocuments !== 1) {
        throw new ConflictException(
          'The selected document already has a version history.',
        );
      }

      // Do not allow the current version to be superseded twice.
      const pendingOrExistingSuccessor = await repository.findOne({
        where: {
          supersedesDocumentId: currentDocument.id,
        },
      });

      if (pendingOrExistingSuccessor) {
        throw new ConflictException(
          'A successor version already exists for this document.',
        );
      }

      // Find the next version number in the original document group.
      const versionResult = await repository
        .createQueryBuilder('document')
        .select('MAX(document.version)', 'maxVersion')
        .where('document.documentGroupId = :groupId', {
          groupId: currentDocument.documentGroupId,
        })
        .getRawOne<{ maxVersion: string | null }>();

      const nextVersion = Number(versionResult?.maxVersion ?? 0) + 1;

      // Link the existing document without moving or re-uploading its file.
      existingDocument.documentGroupId = currentDocument.documentGroupId;
      existingDocument.version = nextVersion;
      existingDocument.isCurrent = false;
      existingDocument.supersedesDocumentId = currentDocument.id;

      const linkedDocument = await repository.save(existingDocument);

      return {
        message: 'Existing document linked as a new version.',
        documentId: linkedDocument.id,
        fileName: linkedDocument.fileName,
        version: linkedDocument.version,
        documentGroupId: linkedDocument.documentGroupId,
        isCurrent: linkedDocument.isCurrent,
        supersedesDocumentId: linkedDocument.supersedesDocumentId,
        status: linkedDocument.status,
      };
    });
  }

  async findQueuedIngestionJobs() {
    return this.ingestionJobsRepository.find({
      where: {
        status: IngestionJobStatus.QUEUED,
      },
      relations: {
        document: true,
      },
      order: {
        createdAt: 'ASC',
      },
    });
  }
  private async createIngestionJob(
    documentId: string,
    manager: EntityManager,
  ): Promise<DocumentIngestionJobEntity> {
    const repository = manager.getRepository(DocumentIngestionJobEntity);

    const job = repository.create({
      documentId,
      status: IngestionJobStatus.QUEUED,
      attemptCount: 0,
      maxAttempts: 3,
    });

    return repository.save(job);
  }

  async findIngestionJobs(dto: FindIngestionJobsDto) {
    const page = dto.page ?? 1;
    const pageSize = dto.pageSize ?? 20;

    const [jobs, total] = await this.ingestionJobsRepository.findAndCount({
      where: dto.status ? { status: dto.status } : {},
      relations: {
        document: true,
      },
      order: {
        createdAt: 'DESC',
      },
      skip: (page - 1) * pageSize,
      take: pageSize,
    });

    return {
      items: jobs,
      total,
      page,
      pageSize,
      totalPages: Math.ceil(total / pageSize),
    };
  }

  async claimNextIngestionJob(): Promise<DocumentIngestionJobEntity | null> {
    return this.dataSource.transaction(async (manager) => {
      const jobsRepository = manager.getRepository(DocumentIngestionJobEntity);

      const documentsRepository = manager.getRepository(DocumentEntity);

      // Avoid repeatedly selecting jobs claimed by another worker.
      const skippedJobIds: string[] = [];

      while (true) {
        // 1. Find the next candidate without acquiring a lock.
        const query = jobsRepository
          .createQueryBuilder('job')
          .where('job.status = :status', {
            status: IngestionJobStatus.QUEUED,
          })
          .andWhere('job.attemptCount < job.maxAttempts')
          .orderBy('job.createdAt', 'ASC');

        if (skippedJobIds.length > 0) {
          query.andWhere('job.id NOT IN (:...skippedJobIds)', {
            skippedJobIds,
          });
        }

        const candidate = await query.getOne();

        if (!candidate) {
          console.log('No queued ingestion jobs available.');
          return null;
        }

        // 2. Lock the document first.
        const document = await documentsRepository.findOne({
          where: { id: candidate.documentId },
          lock: { mode: 'pessimistic_write' },
        });

        if (!document) {
          throw new NotFoundException(
            `Document ${candidate.documentId} associated with job ${candidate.id} was not found.`,
          );
        }

        // 3. Lock the job second.
        const job = await jobsRepository.findOne({
          where: { id: candidate.id },
          lock: { mode: 'pessimistic_write' },
        });

        if (
          !job ||
          job.status !== IngestionJobStatus.QUEUED ||
          job.attemptCount >= job.maxAttempts
        ) {
          skippedJobIds.push(candidate.id);
          continue;
        }

        // 4. Validate that the document is eligible for ingestion.
        const eligibleStatuses = [
          DocumentStatus.UPLOADED,
          DocumentStatus.PENDING,
        ];

        if (!eligibleStatuses.includes(document.status)) {
          throw new ConflictException(
            `Cannot claim ingestion for document with status: ${document.status}`,
          );
        }

        // 5. Claim the job.
        job.status = IngestionJobStatus.PROCESSING;
        job.attemptCount += 1;
        job.startedAt = new Date();
        job.errorMessage = null;

        await jobsRepository.save(job);

        // 6. Update the document within the same transaction.
        document.status = DocumentStatus.PROCESSING;

        await documentsRepository.save(document);

        // 7. Return the claimed job with document details.
        const claimedJob = await jobsRepository.findOne({
          where: { id: job.id },
          relations: { document: true },
        });

        if (!claimedJob) {
          throw new NotFoundException(
            'Claimed ingestion job could not be retrieved.',
          );
        }

        console.log('Claimed ingestion job:', claimedJob.id);

        return claimedJob;
      }
    });
  }

  async completeIngestionJob(
    jobId: string,
  ): Promise<DocumentIngestionJobEntity> {
    return this.dataSource.transaction(async (manager) => {
      const jobsRepository = manager.getRepository(DocumentIngestionJobEntity);

      const documentsRepository = manager.getRepository(DocumentEntity);

      // 1. Find the job to identify its document.
      // This is an initial read, not a lock.
      const existingJob = await jobsRepository.findOne({
        where: { id: jobId },
      });

      if (!existingJob) {
        throw new NotFoundException(`Ingestion job ${jobId} not found`);
      }

      // 2. Lock the document first.
      const document = await documentsRepository.findOne({
        where: { id: existingJob.documentId },
        lock: { mode: 'pessimistic_write' },
      });

      if (!document) {
        throw new NotFoundException(
          'Document associated with job was not found.',
        );
      }

      if (document.status !== DocumentStatus.PROCESSING) {
        throw new ConflictException(
          `Cannot complete ingestion for document with status: ${document.status}`,
        );
      }

      // 3. Lock and validate the ingestion job.
      const job = await jobsRepository.findOne({
        where: { id: jobId },
        lock: { mode: 'pessimistic_write' },
      });

      if (!job) {
        throw new NotFoundException(`Ingestion job ${jobId} not found`);
      }

      if (
        job.status !== IngestionJobStatus.PROCESSING ||
        job.documentId !== document.id
      ) {
        throw new ConflictException(
          'The ingestion job is no longer valid for this document.',
        );
      }

      // 4. Mark the ingestion job as completed.
      job.status = IngestionJobStatus.COMPLETED;
      job.completedAt = new Date();
      job.errorMessage = null;

      await jobsRepository.save(job);

      // 5. Update the associated document.
      document.status = DocumentStatus.INDEXED;
      document.indexedAt = new Date();

      await documentsRepository.save(document);

      // 6. Activate the new version when appropriate.
      if (document.supersedesDocumentId) {
        const previousDocument = await documentsRepository.findOne({
          where: { id: document.supersedesDocumentId },
          lock: { mode: 'pessimistic_write' },
        });

        // Activate only if the immediate predecessor is still current.
        if (
          previousDocument &&
          previousDocument.isCurrent &&
          previousDocument.projectId === document.projectId &&
          previousDocument.documentGroupId === document.documentGroupId
        ) {
          previousDocument.isCurrent = false;
          document.isCurrent = true;

          await documentsRepository.save(previousDocument);
          await documentsRepository.save(document);
        }
      }

      // 7. Return the completed job with document details.
      const completedJob = await jobsRepository.findOne({
        where: { id: job.id },
        relations: { document: true },
      });

      if (!completedJob) {
        throw new NotFoundException(
          'Completed ingestion job could not be retrieved.',
        );
      }

      return completedJob;
    });
  }

  async failIngestionJob(
    jobId: string,
    errorMessage: string,
  ): Promise<DocumentIngestionJobEntity> {
    return this.dataSource.transaction(async (manager) => {
      const jobsRepository = manager.getRepository(DocumentIngestionJobEntity);

      const documentsRepository = manager.getRepository(DocumentEntity);

      // 1. Read the job to identify its document.
      const existingJob = await jobsRepository.findOne({
        where: { id: jobId },
      });

      if (!existingJob) {
        throw new NotFoundException(`Ingestion job ${jobId} not found`);
      }

      // 2. Lock the document first.
      const document = await documentsRepository.findOne({
        where: { id: existingJob.documentId },
        lock: { mode: 'pessimistic_write' },
      });

      if (!document) {
        throw new NotFoundException(
          'Document associated with job was not found.',
        );
      }

      if (document.status !== DocumentStatus.PROCESSING) {
        throw new ConflictException(
          `Cannot fail ingestion for document with status: ${document.status}`,
        );
      }

      // 3. Lock and validate the job.
      const job = await jobsRepository.findOne({
        where: { id: jobId },
        lock: { mode: 'pessimistic_write' },
      });

      if (
        !job ||
        job.status !== IngestionJobStatus.PROCESSING ||
        job.documentId !== document.id
      ) {
        throw new ConflictException(
          'The ingestion job is no longer valid for this document.',
        );
      }

      // 4. Store the error.
      job.errorMessage = errorMessage;

      // 5. Decide whether to retry.
      const canRetry = job.attemptCount < job.maxAttempts;

      job.status = canRetry
        ? IngestionJobStatus.QUEUED
        : IngestionJobStatus.FAILED;

      if (!canRetry) {
        job.completedAt = new Date();
      }

      await jobsRepository.save(job);

      // 6. Update document status.
      document.status = canRetry
        ? DocumentStatus.PENDING
        : DocumentStatus.FAILED;

      document.indexedAt = null;

      await documentsRepository.save(document);

      // 7. Return updated job.
      const updatedJob = await jobsRepository.findOne({
        where: { id: job.id },
        relations: { document: true },
      });

      if (!updatedJob) {
        throw new NotFoundException(
          'Updated ingestion job could not be retrieved.',
        );
      }

      return updatedJob;
    });
  }

  async askQuestion(
    dto: AskDocumentQuestionDto,
  ): Promise<AskDocumentQuestionResponse> {
    const aiServiceUrl = this.configService
      .get<string>('AI_SERVICE_URL', 'http://localhost:8000')
      .replace(/\/+$/, '');

    try {
      const response = await fetch(`${aiServiceUrl}/api/v1/documents/ask`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          question: dto.question,
          project_id: dto.project_id,
          limit: dto.limit,
          document_reference: dto.document_reference,
        }),
        signal: AbortSignal.timeout(120000),
      });

      if (!response.ok) {
        const errorBody = await response.text();

        this.logger.error(
          `AI document service returned HTTP ${response.status}: ${errorBody}`,
        );

        throw new BadGatewayException(
          'Document question-answering service could not process the request.',
        );
      }

      const result = (await response.json()) as AiServiceResponse;

      return result.data;
    } catch (error: unknown) {
      if (error instanceof BadGatewayException) {
        throw error;
      }

      if (error instanceof Error && error.name === 'TimeoutError') {
        this.logger.error('Document question-answering request timed out.');

        throw new ServiceUnavailableException(
          'Document question-answering took too long. Please try again.',
        );
      }

      this.logger.error(
        'Could not connect to document question-answering service.',
        error instanceof Error ? error.stack : undefined,
      );

      throw new ServiceUnavailableException(
        'Document question-answering service is currently unavailable.',
      );
    }
  }

  async getDocumentContent(documentId: string) {
    const document = await this.documentsRepository.findOne({
      where: { id: documentId },
    });

    if (!document) {
      throw new NotFoundException(
        `Document with ID ${documentId} was not found.`,
      );
    }

    const content = await this.storageProvider.get(document.storageKey);

    return {
      content,
      fileName: document.fileName,
      contentType: document.contentType,
    };
  }

  async activateDocumentVersion(documentId: string) {
    return this.dataSource.transaction(async (manager) => {
      const repository = manager.getRepository(DocumentEntity);

      // 1. Find the requested version.
      const candidate = await repository.findOne({
        where: { id: documentId },
      });

      if (!candidate) {
        throw new NotFoundException('Document version not found.');
      }

      // 2. Validate the requested version.
      if (candidate.status !== DocumentStatus.INDEXED) {
        throw new ConflictException(
          'Only successfully indexed versions can be activated.',
        );
      }

      // 3. Lock all versions in this document group.
      const groupDocuments = await repository.find({
        where: {
          projectId: candidate.projectId,
          documentGroupId: candidate.documentGroupId,
        },
        order: { id: 'ASC' },
        lock: { mode: 'pessimistic_write' },
      });

      if (!groupDocuments.length) {
        throw new NotFoundException('Document version history was not found.');
      }

      // 4. Revalidate the candidate after acquiring locks.
      const lockedCandidate = groupDocuments.find(
        (document) => document.id === documentId,
      );

      if (!lockedCandidate) {
        throw new NotFoundException(
          'Document version not found in this group.',
        );
      }

      if (lockedCandidate.status !== DocumentStatus.INDEXED) {
        throw new ConflictException(
          'Only successfully indexed versions can be activated.',
        );
      }

      if (lockedCandidate.isCurrent) {
        throw new ConflictException('This version is already current.');
      }

      // 5. Deactivate the existing current version first.
      await repository
        .createQueryBuilder()
        .update(DocumentEntity)
        .set({ isCurrent: false })
        .where('projectId = :projectId', {
          projectId: lockedCandidate.projectId,
        })
        .andWhere('documentGroupId = :groupId', {
          groupId: lockedCandidate.documentGroupId,
        })
        .andWhere('isCurrent = :isCurrent', {
          isCurrent: true,
        })
        .execute();

      // 6. Activate the requested version.
      await repository
        .createQueryBuilder()
        .update(DocumentEntity)
        .set({ isCurrent: true })
        .where('id = :documentId', {
          documentId: lockedCandidate.id,
        })
        .execute();

      return {
        message: 'Document version activated successfully.',
        documentId: lockedCandidate.id,
        fileName: lockedCandidate.fileName,
        version: lockedCandidate.version,
        isCurrent: true,
        status: lockedCandidate.status,
      };
    });
  }

  async deleteDocumentVersion(documentId: string, projectId: string) {
    if (!projectId?.trim()) {
      throw new BadRequestException('Project ID is required.');
    }

    const normalizedProjectId = projectId.trim();

    // Keep storage details outside the transaction.
    let storageKey = '';

    const result = await this.dataSource.transaction(async (manager) => {
      const documentsRepository = manager.getRepository(DocumentEntity);

      // 1. Find and lock the requested document.
      const document = await documentsRepository.findOne({
        where: { id: documentId },
        lock: { mode: 'pessimistic_write' },
      });

      if (!document) {
        throw new NotFoundException(`Document ${documentId} was not found.`);
      }

      // 2. Validate project ownership BEFORE making changes.
      if (document.projectId !== normalizedProjectId) {
        throw new NotFoundException(
          'Document was not found in the specified project.',
        );
      }

      storageKey = document.storageKey;

      // 3. Lock all versions belonging to this document group.
      const groupDocuments = await documentsRepository.find({
        where: {
          projectId: document.projectId,
          documentGroupId: document.documentGroupId,
        },
        order: {
          version: 'DESC',
        },
        lock: { mode: 'pessimistic_write' },
      });

      // 4. Find the best replacement if deleting the current version.
      const replacement = document.isCurrent
        ? groupDocuments.find(
            (item) =>
              item.id !== document.id && item.status === DocumentStatus.INDEXED,
          )
        : undefined;

      // 5. Clear the current flag before activating another version.
      if (document.isCurrent) {
        for (const item of groupDocuments) {
          item.isCurrent = false;
        }

        await documentsRepository.save(groupDocuments);
      }

      // 6. Delete all RAG chunks belonging to this document.
      await manager.query(
        `
      DELETE FROM knowledge_chunks
      WHERE document_id = $1
      `,
        [document.id],
      );

      // 7. Delete the document.
      // Associated ingestion jobs are deleted through ON DELETE CASCADE.
      await documentsRepository.remove(document);

      // 8. Activate the highest-version remaining indexed document.
      if (replacement) {
        replacement.isCurrent = true;
        await documentsRepository.save(replacement);
      }

      return {
        deletedDocumentId: document.id,
        deletedVersion: document.version,
        documentGroupId: document.documentGroupId,
        activatedDocumentId: replacement?.id ?? null,
        activatedVersion: replacement?.version ?? null,
      };
    });

    // 9. Delete the physical file only after the database commits.
    let storageCleanupPending = false;

    try {
      await this.storageProvider.delete(storageKey);
    } catch (error) {
      storageCleanupPending = true;

      Logger.error(
        `Document ${documentId} was deleted from the database, but its physical file could not be deleted. Storage key: ${storageKey}`,
        error instanceof Error ? error.stack : String(error),
        DocumentsService.name,
      );
    }

    return {
      success: true,
      message: storageCleanupPending
        ? 'Document deleted from the database. Physical file cleanup is pending.'
        : 'Document version deleted successfully.',
      ...result,
      storageCleanupPending,
    };
  }
}
