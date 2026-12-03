
export type ApiDocumentType =
  | 'TTD'
  | 'API_SPECIFICATION'
  | 'TECHNICAL_DESIGN'
  | 'REQUIREMENTS'
  | 'GENERAL';

export interface UploadDocumentRequest {
  projectId: string;
  documentType: ApiDocumentType;
  description?: string;
  previousDocumentId?: string;

}

export interface ApiDocument {
  documentId: string;
  fileName: string;
  projectId: string;
  documentType: string;
  description?: string;
  fileSize: number;
  version: number;
  status: string;
  isCurrent: boolean;
  documentGroupId?: string;
  supersedesDocumentId?: string;
  uploadedAt: string;
  indexedAt?: string;
}
