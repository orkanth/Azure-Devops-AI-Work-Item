import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { HttpClient, HttpParams } from '@angular/common/http';
import { WorkItemsQuery } from '../../shared/models/work-items-query.model';
import { GeneratedFeature } from '../../shared/models/generated-board.model';
export interface ApiHealth {
  status: string;
  service: string;
}

export interface ApiWorkItem {
  id: number;
  type: 'Epic' | 'Feature' | 'User Story' | 'Task' | 'Bug';
  title: string;
  description?: string;
  acceptanceCriteria?: string;
  state: string;
  assignedTo: string;
  assignedToEmail?: string;
  priority: string;
  parentId?: number;
  updatedAt: string;
  url?: string;
  isContextOnly?: boolean;
}

export interface ApiWorkItemsPage {
  items: ApiWorkItem[];
  total: number;
  page: number;
  pageSize: number;
}
export interface CreateApiWorkItemRequest {
  type: ApiWorkItem['type'];
  title: string;
  description?: string;
  acceptanceCriteria?: string;
  assignedTo?: string;
  priority?: string;
  parentId?: number;
}

export interface UpdateApiWorkItemRequest {
  title?: string;
  description?: string;
  acceptanceCriteria?: string;
  state?: string;
  assignedTo?: string;
  priority?: string;
}
export interface PublishEpicRequest {
  publishId: string;
  title: string;
  description: string;
  features: GeneratedFeature[];
}

export interface PublishWorkItemsResponse {
  success: boolean;
  status: 'completed' | 'partial' | 'failed' | 'already-published';
  message: string;
  existingEpicId?: number;
  created: Array<{
    id: number;
    type: string;
    title: string;
    parentId?: number;
    url: string;
  }>;
  errors: Array<{
    type: string;
    title: string;
    message: string;
  }>;
}
export interface ApiWorkItemSummary {
  total: number;
  active: number;
  newItems: number;
  completed: number;
}

export interface ApiDocument {
  message: any;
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
}
export interface UploadDocumentRequest {
  projectId: string;
  documentType: ApiDocumentType;
  description?: string;
  previousDocumentId?: string;
}
export interface JiraProject {
  id: string;
  key: string;
  name: string;
  project_type_key?: string;
  description?: string | null;
}
@Injectable({
  providedIn: 'root',
})
export class ApiService {
  private readonly http = inject(HttpClient);

  private readonly baseUrl = environment.apiBaseUrl.replace(/\/+$/, '');

  getHealth(): Observable<ApiHealth> {
    return this.http.get<ApiHealth>(`${this.baseUrl}/health`);
  }
  
  listJiraProjects(): Observable<unknown> {
    return this.http.post<unknown>(`${this.baseUrl}/jira/tools/call`, {
      toolName: 'jira_list_projects',
      arguments: {},
    });
  }
  getWorkItems(query: WorkItemsQuery) {
    let params = new HttpParams()
      .set('page', query.page)
      .set('pageSize', query.pageSize)
      .set('sortBy', query.sortBy ?? 'id')
      .set('sortOrder', query.sortOrder ?? 'DESC');

    if (query.search?.trim()) {
      params = params.set('search', query.search.trim());
    }

    if (query.type) {
      params = params.set('type', query.type);
    }

    if (query.state) {
      params = params.set('state', query.state);
    }

    return this.http.get<ApiWorkItemsPage>(`${this.baseUrl}/work-items`, {
      params,
    });
  }

  createWorkItem(request: CreateApiWorkItemRequest): Observable<ApiWorkItem> {
    return this.http.post<ApiWorkItem>(`${this.baseUrl}/work-items`, request);
  }
  updateWorkItem(id: number, payload: UpdateApiWorkItemRequest) {
    return this.http.patch<ApiWorkItem>(
      `${this.baseUrl}/work-items/${id}`,
      payload,
    );
  }

  deleteWorkItem(id: number) {
    return this.http.delete<{ message?: string }>(
      `${this.baseUrl}/work-items/${id}`,
      {
        body: { confirm: true },
      },
    );
  }

  publishGeneratedBoard(
    request: PublishEpicRequest,
  ): Observable<PublishWorkItemsResponse> {
    return this.http.post<PublishWorkItemsResponse>(
      `${this.baseUrl}/work-items/publish`,
      request,
    );
  }

  getWorkItemSummary(): Observable<ApiWorkItemSummary> {
    return this.http.get<ApiWorkItemSummary>(
      `${this.baseUrl}/work-items/summary`,
    );
  }

  getDocuments(projectId: string): Observable<ApiDocument[]> {
    const params = new HttpParams().set('project_id', projectId);

    return this.http.get<ApiDocument[]>(`${this.baseUrl}/documents`, {
      params,
    });
  }

  uploadDocument(
    file: File,
    request: UploadDocumentRequest,
  ): Observable<ApiDocument> {
    const formData = new FormData();

    formData.append('file', file);
    formData.append('projectId', request.projectId);
    formData.append('documentType', request.documentType);

    if (request.description?.trim()) {
      formData.append('description', request.description.trim());
    }
    if (request.previousDocumentId) {
      formData.append('previousDocumentId', request.previousDocumentId);
    }
    return this.http.post<ApiDocument>(`${this.baseUrl}/documents`, formData);
  }

  activateDocumentVersion(documentId: string) {
    return this.http.post<ApiDocument>(
      `${this.baseUrl}/documents/${documentId}/versions/activate`,
      {},
    );
  }
  deleteDocumentVersion(
    documentId: string,
    projectId: string,
  ): Observable<{ message?: string; storageCleanupPending?: boolean }> {
    const params = new HttpParams().set('project_id', projectId);

    return this.http.delete<{
      message?: string;
      storageCleanupPending?: boolean;
    }>(`${this.baseUrl}/documents/${documentId}`, {
      params,
    });
  }
  getDocumentContent(documentId: string) {
    return this.http.get(`${this.baseUrl}/documents/${documentId}/content`, {
      responseType: 'blob',
    });
  }
}
