import {
  BadRequestException,
  Body,
  Controller,
  Get,
  Delete,
  Param,
  ParseUUIDPipe,
  Post,
  UploadedFile,
  UseInterceptors,
  Query,
  Header,
  StreamableFile,
  HttpCode,
  HttpStatus,
} from '@nestjs/common';

import { FileInterceptor } from '@nestjs/platform-express';
import { CreateDocumentDto } from './dto/create-document.dto';
import { DocumentsService } from './documents.service';
import { FindIngestionJobsDto } from './dto/find-ingestion-jobs.dto';
import { AskDocumentQuestionDto } from './dto/ask-document-question.dto';
import { InternalService } from '../auth/decorators/internal-service.decorator';

@Controller('documents')
export class DocumentsController {
  constructor(private readonly documentsService: DocumentsService) {}

  @Post()
  @UseInterceptors(
    FileInterceptor('file', {
      limits: {
        fileSize: 20 * 1024 * 1024,
      },
    }),
  )
  upload(
    @UploadedFile() file: Express.Multer.File,
    @Body() dto: CreateDocumentDto,
  ) {
    if (!file) {
      throw new BadRequestException('Document file is required.');
    }

    return this.documentsService.upload(file, dto);
  }

  @Get('ingestion-jobs')
  findIngestionJobs(@Query() dto: FindIngestionJobsDto) {
    return this.documentsService.findIngestionJobs(dto);
  }

  // Internal worker authentication required
  @InternalService()
  @Post('ingestion-jobs/claim')
  @HttpCode(HttpStatus.OK)
  async claimNextIngestionJob() {
    const job = await this.documentsService.claimNextIngestionJob();
    return { job };
  }

  // Internal worker authentication required
  @InternalService()
  @Post('ingestion-jobs/:jobId/complete')
  completeIngestionJob(@Param('jobId', ParseUUIDPipe) jobId: string) {
    return this.documentsService.completeIngestionJob(jobId);
  }

  // Internal worker authentication required
  @InternalService()
  @Post('ingestion-jobs/:jobId/fail')
  failIngestionJob(
    @Param('jobId', ParseUUIDPipe) jobId: string,
    @Body('errorMessage') errorMessage: string,
  ) {
    return this.documentsService.failIngestionJob(jobId, errorMessage);
  }

  @Get(':documentId')
  findById(@Param('documentId', ParseUUIDPipe) documentId: string) {
    return this.documentsService.findById(documentId);
  }

  @Post('ask')
  askQuestion(@Body() dto: AskDocumentQuestionDto) {
    return this.documentsService.askQuestion(dto);
  }

  @InternalService()
  @Get(':documentId/content')
  @Header('Cache-Control', 'no-store')
  async getDocumentContent(
    @Param('documentId', ParseUUIDPipe) documentId: string,
  ) {
    const document = await this.documentsService.getDocumentContent(documentId);

    return new StreamableFile(document.content, {
      type: document.contentType,
      disposition: 'attachment',
    });
  }

  @Post(':documentId/versions/link')
  linkExistingDocumentAsVersion(
    @Param('documentId', ParseUUIDPipe) currentDocumentId: string,
    @Body('existingDocumentId', ParseUUIDPipe)
    existingDocumentId: string,
  ) {
    return this.documentsService.linkExistingDocumentAsVersion(
      currentDocumentId,
      existingDocumentId,
    );
  }

  @Post(':documentId/versions/activate')
  activateDocumentVersion(
    @Param('documentId', ParseUUIDPipe) documentId: string,
  ) {
    return this.documentsService.activateDocumentVersion(documentId);
  }

  @Get()
  findByProjectId(@Query('project_id') projectId: string) {
    return this.documentsService.findByProjectId(projectId);
  }

  @Delete(':documentId')
  @HttpCode(HttpStatus.OK)
  deleteDocument(
    @Param('documentId', ParseUUIDPipe) documentId: string,
    @Query('project_id') projectId: string,
  ) {
    if (!projectId?.trim()) {
      throw new BadRequestException('Project ID is required.');
    }

    return this.documentsService.deleteDocumentVersion(
      documentId,
      projectId.trim(),
    );
  }
}
