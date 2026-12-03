import { CommonModule } from '@angular/common';
import { Component, inject, OnInit } from '@angular/core';
import { AppFeedbackService } from '../../../core/services/app-feedback.service';
import { ApiService } from '../../../core/services/api.service';
import { environment } from '../../../../environments/environment';
import {
  ApiDocument,
  ApiDocumentType,
  UploadDocumentRequest,
} from '../../../shared/models/document.model';
import { FormsModule } from '@angular/forms';
import { TableModule } from 'primeng/table';
@Component({
  selector: 'app-documents-page',
  standalone: true,
  imports: [CommonModule, FormsModule, TableModule],
  templateUrl: './documents-page.component.html',
  styleUrl: './documents-page.component.css',
})
export class DocumentsPageComponent implements OnInit {
  readonly feedback = inject(AppFeedbackService);
  private readonly apiService = inject(ApiService);

  readonly maxFileSize = 20 * 1024 * 1024;
  readonly projectId = environment.projectId;

  readonly documentTypes: { label: string; value: ApiDocumentType }[] = [
    { label: 'Technical Design', value: 'TECHNICAL_DESIGN' },
    { label: 'API Specification', value: 'API_SPECIFICATION' },
    { label: 'Requirements', value: 'REQUIREMENTS' },
    { label: 'Technical To-Do Document', value: 'TTD' },
    { label: 'General', value: 'GENERAL' },
  ];

  documents: ApiDocument[] = [];

  selectedFile: File | null = null;
  documentType: ApiDocumentType = 'GENERAL';
  description = '';

  loadingDocuments = false;
  uploading = false;
  activatingDocumentId: string | null = null;
  isDragging = false;

  uploadMessage = '';
  errorMessage = '';
  searchTerm = '';
  selectedStatus = 'ALL';
  first = 0;
  pageSize = 10;

  readonly statusOptions = [
    { label: 'All statuses', value: 'ALL' },
    { label: 'Indexed', value: 'indexed' },
    { label: 'Processing', value: 'processing' },
    { label: 'Pending', value: 'pending' },
    { label: 'Uploaded', value: 'uploaded' },
    { label: 'Failed', value: 'failed' },
  ];
  selectedPreviousDocumentId = '';

  deletingDocumentId: string | null = null;
  successMessage = '';
  documentToDelete: ApiDocument | null = null;
  ngOnInit(): void {
    this.loadDocuments();
  }

  get uploadedFileName(): string {
    return this.selectedFile?.name ?? '';
  }

  loadDocuments(): void {
    this.loadingDocuments = true;
    this.errorMessage = '';

    this.apiService.getDocuments(this.projectId).subscribe({
      next: (documents) => {
        this.documents = documents ?? [];
        this.loadingDocuments = false;

        console.table(
          this.documents.map((document) => ({
            documentId: document.documentId,
            fileName: document.fileName,
            version: document.version,
            documentGroupId: document.documentGroupId,
            isCurrent: document.isCurrent,
          })),
        );
      },
      error: (error) => {
        this.loadingDocuments = false;
        this.errorMessage =
          error?.error?.message || 'Unable to load documents.';
      },
    });
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];

    if (file) {
      this.selectFile(file);
    }

    input.value = '';
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.isDragging = true;
  }

  onDragLeave(event: DragEvent): void {
    event.preventDefault();
    this.isDragging = false;
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.isDragging = false;

    const file = event.dataTransfer?.files?.[0];

    if (file) {
      this.selectFile(file);
    }
  }

  private selectFile(file: File): void {
    this.uploadMessage = '';
    this.errorMessage = '';

    const validExtension = /\.(pdf|docx)$/i.test(file.name);

    const validMimeType =
      !file.type ||
      [
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      ].includes(file.type);

    if (!validExtension || !validMimeType) {
      this.selectedFile = null;
      this.errorMessage = 'Choose a valid PDF or Word (.docx) document.';
      return;
    }

    if (file.size > this.maxFileSize) {
      this.selectedFile = null;
      this.errorMessage = 'File size cannot exceed 20 MB.';
      return;
    }

    if (file.size === 0) {
      this.selectedFile = null;
      this.errorMessage = 'The selected file is empty.';
      return;
    }

    this.selectedFile = file;
    this.feedback.clear();
  }

  uploadDocument(): void {
    if (!this.selectedFile || this.uploading) {
      return;
    }

    const request: UploadDocumentRequest = {
      projectId: this.projectId,
      documentType: this.documentType,
      description: this.description.trim() || undefined,
      previousDocumentId: this.selectedPreviousDocumentId || undefined,
    };

    this.uploading = true;
    this.uploadMessage = '';
    this.errorMessage = '';

    this.apiService.uploadDocument(this.selectedFile, request).subscribe({
      next: (document) => {
        this.uploading = false;
        this.uploadMessage = document.message
          ? document.message
          : `${document.fileName} uploaded successfully.`;
        this.selectedFile = null;
        this.description = '';
        this.documentType = 'GENERAL';
        this.selectedPreviousDocumentId = '';

        this.loadDocuments();
      },
      error: (error) => {
        this.uploading = false;
        this.errorMessage =
          error?.error?.message || 'Document upload failed. Please try again.';
      },
    });
  }

  activateVersion(document: ApiDocument): void {
    if (
      document.isCurrent ||
      this.activatingDocumentId ||
      this.deletingDocumentId
    ) {
      return;
    }

    if (!this.isIndexed(document.status)) {
      this.errorMessage = 'Only indexed documents can be activated.';
      return;
    }

    this.activatingDocumentId = document.documentId;
    this.errorMessage = '';

    this.apiService.activateDocumentVersion(document.documentId).subscribe({
      next: () => {
        this.activatingDocumentId = null;

        this.feedback.show(
          `"${document.fileName}" Version ${document.version} is now active.`,
          'success',
        );

        this.loadDocuments();
      },
      error: (error) => {
        this.activatingDocumentId = null;
        this.errorMessage =
          error?.error?.message || 'Unable to activate this version.';
      },
    });
  }

  clearUpload(): void {
    this.selectedFile = null;
    this.uploadMessage = '';
    this.errorMessage = '';
    this.description = '';
    this.documentType = 'GENERAL';
    this.selectedPreviousDocumentId = '';
  }

  isIndexed(status: string): boolean {
    return status?.toLowerCase() === 'indexed';
  }

  getStatusClass(status: string): string {
    switch (status?.toLowerCase()) {
      case 'indexed':
        return 'status-indexed';
      case 'processing':
      case 'pending':
      case 'uploaded':
        return 'status-processing';
      case 'failed':
        return 'status-failed';
      default:
        return 'status-unknown';
    }
  }

  formatFileSize(bytes: number): string {
    if (!bytes) return '0 B';

    const units = ['B', 'KB', 'MB', 'GB'];
    const index = Math.floor(Math.log(bytes) / Math.log(1024));

    return `${(bytes / Math.pow(1024, index)).toFixed(1)} ${units[index]}`;
  }

  trackByDocument(_index: number, document: ApiDocument): string {
    return document.documentId;
  }

  get indexedDocumentCount(): number {
    return this.documents.filter(
      (document) => this.isIndexed(document.status) && document.isCurrent,
    ).length;
  }
  get filteredDocuments(): ApiDocument[] {
    const search = this.searchTerm.trim().toLowerCase();

    return this.documents.filter((document) => {
      const matchesSearch =
        !search ||
        document.fileName?.toLowerCase().includes(search) ||
        document.documentType?.toLowerCase().includes(search) ||
        document.status?.toLowerCase().includes(search);

      const matchesStatus =
        this.selectedStatus === 'ALL' ||
        document.status?.toLowerCase() === this.selectedStatus;

      return matchesSearch && matchesStatus;
    });
  }

  onSearchChange(value: string): void {
    this.searchTerm = value;
    this.first = 0;
  }

  onStatusChange(value: string): void {
    this.selectedStatus = value;
    this.first = 0;
  }

  onPageSizeChange(value: string): void {
    this.pageSize = Number(value);
    this.first = 0;
  }

  get availableVersionSources(): ApiDocument[] {
    return this.documents.filter(
      (document) => document.isCurrent && this.isIndexed(document.status),
    );
  }

  confirmDeleteVersion(document: ApiDocument): void {
    if (this.deletingDocumentId || this.activatingDocumentId) {
      return;
    }

    this.documentToDelete = document;
    this.errorMessage = '';
  }

  cancelDeleteVersion(): void {
    if (this.deletingDocumentId) {
      return;
    }

    this.documentToDelete = null;
  }

  deleteVersion(): void {
    const document = this.documentToDelete;

    if (!document || this.deletingDocumentId || this.activatingDocumentId) {
      return;
    }

    this.deletingDocumentId = document.documentId;
    this.errorMessage = '';
    this.feedback.clear();

    this.apiService
      .deleteDocumentVersion(document.documentId, this.projectId)
      .subscribe({
        next: (response) => {
          this.deletingDocumentId = null;
          this.documentToDelete = null;

          this.feedback.show(
            response?.storageCleanupPending
              ? 'Document version deleted. Storage cleanup is pending.'
              : response?.message ||
                  `Version ${document.version} deleted successfully.`,
            response?.storageCleanupPending ? 'info' : 'success',
          );

          this.loadDocuments();
        },
        error: (error) => {
          this.deletingDocumentId = null;

          const message =
            error?.error?.message || 'Unable to delete this document version.';

          this.errorMessage = message;
          this.feedback.show(message, 'error');
        },
      });
  }
}
