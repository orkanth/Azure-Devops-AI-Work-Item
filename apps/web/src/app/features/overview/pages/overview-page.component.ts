import {
  Component,
  computed,
  effect,
  inject,
  signal,
  OnInit,
  HostListener,
} from '@angular/core';
import { AppFeedbackService } from '../../../core/services/app-feedback.service';
import { WorkspaceNavigationService } from '../../../core/services/workspace-navigation.service';
import { WorkItemTableComponent } from '../../../shared/components/work-item-table/work-item-table.component';
import {
  PromptProposal,
  WorkItem,
} from '../../../shared/models/work-item.model';
import { WORK_ITEM_STORE } from '../../work-items/data-access/work-item-store';
import { OverviewStatsComponent } from '../components/overview-stats/overview-stats.component';
import { PromptComposerComponent } from '../components/prompt-composer/prompt-composer.component';
import { BoardGenerationService } from '../../generator/data-access/board-generation.service';
import { GeneratedBoardStore } from '../../work-items/data-access/generated-board.store';
import { firstValueFrom } from 'rxjs';
import { ApiService, JiraProject } from '../../../core/services/api.service';

import { ChatService } from '../data-access/chat.service';
import { environment } from '../../../../environments/environment';
import { marked } from 'marked';
import {
  ChatResponse,
  ChatSource,
  GeneratedWorkItem,
  PublishedWorkItem,
} from '../models/chat.model';
import { DatePipe } from '@angular/common';
type Provider = 'azure-devops' | 'jira';

interface CurrentUser {
  id: number;
  name: string;
  email: string;
  role: string;
  providers: Provider[];
}

@Component({
  selector: 'app-overview-page',
  standalone: true,
  imports: [
    OverviewStatsComponent,
    PromptComposerComponent,
    WorkItemTableComponent,
    DatePipe,
  ],
  templateUrl: './overview-page.component.html',
  styleUrl: './overview-page.component.css',
})
export class OverviewPageComponent implements OnInit {
  private readonly workItemStore = inject(WORK_ITEM_STORE);
  private readonly feedback = inject(AppFeedbackService);
  private readonly navigation = inject(WorkspaceNavigationService);
  private readonly boardGenerationService = inject(BoardGenerationService);
  private readonly generatedBoardStore = inject(GeneratedBoardStore);
  private readonly apiService = inject(ApiService);
  private readonly chatService = inject(ChatService);

  readonly chatResponse = signal<ChatResponse | null>(null);
  readonly isChatLoading = signal(false);
  readonly chatError = signal<string | null>(null);
  readonly jiraProjects = signal<JiraProject[]>([]);
  readonly selectedJiraProjectKey = signal<string>('');
  private conversationId: string = crypto.randomUUID();
  readonly visibleWorkItemCount = signal(4);

  constructor() {
    effect(() => {
      const prompt = this.navigation.promptSeed();
      if (prompt) {
        this.promptText = prompt;
        this.navigation.clearPromptSeed();
      }
    });
  }

  readonly items = this.workItemStore.items;
  readonly stats = computed(() => this.workItemStore.getCounts());
  readonly samplePrompts: string[] = [
    'Create a user story for password reset',
    'Assign task #104 to Alex Morgan',
    'Move API validation to Done',
    'Delete task #106',
  ];
  readonly isGeneratingBoard = signal(false);
  readonly generationError = signal<string | null>(null);
  readonly generationSuccess = signal<string | null>(null);
  readonly isPublishingBoard = signal(false);
  promptText = '';
  pendingProposal: PromptProposal | null = null;
  deleteAcknowledged = false;
  ngOnInit(): void {
    if (this.selectedProvider() === 'azure-devops') {
      void this.loadAzureDashboard();
    } else if (this.selectedProvider() === 'jira') {
      void this.loadJiraProjects();
    }
  }

  private async loadAzureDashboard(): Promise<void> {
    try {
      await Promise.all([
        this.workItemStore.refresh(),
        this.loadDashboardSummary(),
      ]);
    } catch (error) {
      console.error('Failed to load Azure DevOps dashboard:', error);
    }
  }
  private async loadJiraProjects(): Promise<void> {
    try {
      const response = (await firstValueFrom(
        this.apiService.listJiraProjects(),
      )) as {
        success: boolean;
        projects: JiraProject[];
      };

      if (!response.success) {
        throw new Error('Unable to retrieve Jira projects.');
      }

      this.jiraProjects.set(response.projects);

      // Automatically select the first available project.
      const firstProject = response.projects[0];

      if (!this.selectedJiraProjectKey() && firstProject) {
        this.selectedJiraProjectKey.set(firstProject.key);
      }

      console.log('[Jira] Projects loaded:', this.jiraProjects());
      console.log('[Jira] Selected project:', this.selectedJiraProjectKey());
    } catch (error) {
      console.error('[Jira] Failed to load projects:', error);
    }
  }
  private async loadDashboardSummary(): Promise<void> {
    try {
      await this.workItemStore.refreshSummary();
    } catch (error) {
      console.error('Failed to load dashboard summary:', error);
    }
  }

  navigateToWorkItems(): void {
    this.navigation.navigateTo('work-items');
  }

  startEdit(item: WorkItem): void {
    this.navigation.requestEdit(item);
  }

  async submitPrompt(): Promise<void> {
    this.visibleWorkItemCount.set(4);
    const prompt = this.promptText.trim();

    if (!prompt || this.isChatLoading()) {
      return;
    }

    this.feedback.clear();
    this.chatError.set(null);
    this.chatResponse.set(null);
    this.isChatLoading.set(true);

    try {
      const provider = this.selectedProvider();

      const response = await firstValueFrom(
        this.chatService.sendMessage({
          question: prompt,
          conversation_id: this.conversationId,
          project_id: environment.projectId,
          provider,
          ...(provider === 'jira'
            ? { project_key: this.selectedJiraProjectKey() }
            : {}),
        }),
      );

      console.log('[Chat] Full response:', response);
      console.log('[Chat] Agent response:', response.agent_response);
      console.log('[Chat] Publishing result:', response.publishing_result);
      this.chatResponse.set(response);
      this.conversationId = response.conversation_id;

      if (response.status === 'error') {
        this.chatError.set(response.error ?? response.agent_response);
      } else {
        this.promptText = '';

        // Successful work-item creation/publishing
        if (response.publishing_result != null) {
          await this.refreshWorkItems();
        }
      }
    } catch (error) {
      console.error('Chat request failed:', error);

      this.chatError.set(
        'DevFlow AI could not process your request. Please try again.',
      );
    } finally {
      this.isChatLoading.set(false);
    }
  }

  private async refreshWorkItems(): Promise<void> {
    try {
      console.log('[WorkItems] Refresh started');

      await Promise.all([
        this.workItemStore.refresh(),
        this.loadDashboardSummary(),
      ]);

      console.log('[WorkItems] Refresh completed');
      console.log(
        '[WorkItems] Current items:',
        this.workItemStore.items().length,
      );
      console.log(
        '[WorkItems] Latest items:',
        this.workItemStore.items().slice(0, 5),
      );
    } catch (error) {
      console.error('[WorkItems] List refresh failed:', error);
    }
  }

  selectCandidate(item: WorkItem): void {
    const proposal = this.pendingProposal;
    if (!proposal || proposal.kind !== 'ambiguous' || !proposal.actionKind)
      return;

    const actionKind = proposal.actionKind;
    this.pendingProposal = {
      ...proposal,
      kind: actionKind,
      target: item,
      candidates: undefined,
      error: undefined,
      description: this.describeSelectedTarget(actionKind, item, proposal),
    };
    this.deleteAcknowledged = false;
  }

  dismissProposal(): void {
    this.pendingProposal = null;
    this.deleteAcknowledged = false;
  }

  async applyProposal(): Promise<void> {
    const proposal = this.pendingProposal;
    if (!proposal || ['unknown', 'ambiguous'].includes(proposal.kind)) return;

    try {
      if (
        proposal.kind === 'create' &&
        proposal.newItem?.type &&
        proposal.newItem.title
      ) {
        const created = await this.workItemStore.create({
          type: proposal.newItem.type,
          title: proposal.newItem.title,
          state: proposal.newItem.state ?? 'New',
          assignedTo: proposal.newItem.assignedTo ?? 'Unassigned',
          priority: proposal.newItem.priority ?? 'Medium',
          parentId: proposal.newItem.parentId,
        });

        await this.refreshWorkItems();

        this.finishAction(
          `Created demo ${created.type} #${created.id}: ${created.title}`,
        );
        return;
      }

      if (!proposal.target) return;

      if (proposal.kind === 'delete') {
        if (!this.deleteAcknowledged) return;
        const { id, title } = proposal.target;
        await this.workItemStore.delete(id);
        await this.refreshWorkItems();
        this.finishAction(
          `Deleted demo work item #${id}: ${title}. Child items were kept and detached from the deleted parent`,
        );
        return;
      }

      if (proposal.kind === 'assign' && proposal.assignee) {
        await this.workItemStore.update(proposal.target.id, {
          assignedTo: proposal.assignee,
        });
        await this.refreshWorkItems();
        this.finishAction(
          `Assigned demo work item #${proposal.target.id} to ${proposal.assignee}`,
        );
        return;
      }

      if (proposal.kind === 'update' && proposal.changes) {
        await this.workItemStore.update(proposal.target.id, proposal.changes);
        await this.refreshWorkItems();
        this.finishAction(`Updated demo work item #${proposal.target.id}`);
      }
    } catch {
      this.feedback.show(
        'The work-item change could not be completed. Please review the request and try again.',
        'error',
      );
    }
  }

  private finishAction(message: string): void {
    this.pendingProposal = null;
    this.deleteAcknowledged = false;
    this.promptText = '';
    this.feedback.show(
      `${message}. Changes are currently saved only in this browser demo; Azure DevOps is not connected.`,
      'success',
    );
  }

  private describeSelectedTarget(
    kind: PromptProposal['actionKind'],
    item: WorkItem,
    previous: PromptProposal,
  ): string {
    if (kind === 'delete')
      return `Delete ${item.type} #${item.id}: “${item.title}”`;
    if (kind === 'assign') {
      return `Assign ${item.type} #${item.id} to ${previous.assignee ?? 'the selected user'}`;
    }
    if (kind === 'update') {
      if (previous.changes?.state) {
        return `Set ${item.type} #${item.id} to ${previous.changes.state}`;
      }
      if (previous.changes?.title) {
        return `Rename ${item.type} #${item.id} to “${previous.changes.title}”`;
      }
      return `Update ${item.type} #${item.id}`;
    }
    return previous.description;
  }
  async publishGeneratedBoard(): Promise<void> {
    const epic = this.generatedBoardStore.generatedEpic();
    const publishId = this.generatedBoardStore.publishId();

    if (!epic || !publishId || this.isPublishingBoard()) {
      return;
    }

    this.isPublishingBoard.set(true);
    this.generationError.set(null);

    try {
      const response = await firstValueFrom(
        this.apiService.publishGeneratedBoard({
          publishId,
          title: epic.title,
          description: epic.description,
          features: epic.features,
        }),
      );

      if (response.status !== 'completed' || !response.success) {
        this.generationError.set(response.message);

        console.error('Publishing result:', response);

        return;
      }

      // Publishing completed successfully.
      this.generatedBoardStore.clearGeneratedBoard();

      // Refresh actual Azure DevOps work items.
      try {
        await this.refreshWorkItems();

        this.generationSuccess.set(
          'Work items successfully created in Azure DevOps!',
        );
      } catch (refreshError) {
        console.error('Board refresh failed:', refreshError);

        this.generationSuccess.set(
          'Work items were published successfully, but the Board could not refresh. Please refresh it again.',
        );
      }
    } catch (error) {
      console.error('Publishing failed:', error);

      this.generationError.set(
        'Publishing failed. The generated hierarchy has been retained.',
      );
    } finally {
      this.isPublishingBoard.set(false);
    }
  }

  showAllWorkItems(total: number): void {
    this.visibleWorkItemCount.set(total);
  }

  getPublishedWorkItem(item: GeneratedWorkItem): PublishedWorkItem | undefined {
    const publishing = this.chatResponse()?.publishing_result;

    const publishedItems = [
      ...(publishing?.created ?? []),
      ...(publishing?.reused ?? []),
    ];

    return publishedItems.find(
      (published) =>
        published.title.trim().toLowerCase() ===
        item.title.trim().toLowerCase(),
    );
  }

  getAzureBoardsUrl(workItemId: number): string {
    return `${environment.azureDevOpsOrgUrl}/${environment.projectId}/_workitems/edit/${workItemId}`;
  }
  openSourceDocument(source: ChatSource): void {
    this.apiService.getDocumentContent(source.document_id).subscribe({
      next: (blob) => {
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');

        link.href = url;
        link.download = source.file_name;
        link.click();

        window.URL.revokeObjectURL(url);
      },
      error: () => {
        this.chatError.set('Unable to download the source document.');
      },
    });
  }

  uniqueSources(sources: ChatSource[] | null | undefined): ChatSource[] {
    if (!sources?.length) {
      return [];
    }

    return Array.from(
      new Map(sources.map((source) => [source.document_id, source])).values(),
    );
  }

  getCitedSources(response: ChatResponse): ChatSource[] {
    const answer = response.agent_response ?? '';

    const citedSourceNumbers = new Set(
      [...answer.matchAll(/\[Source\s+(\d+)\]/gi)].map((match) =>
        Number(match[1]),
      ),
    );

    if (!citedSourceNumbers.size) {
      return [];
    }

    return (response.sources ?? []).filter((source) => {
      const match = source.source.match(/^Source\s+(\d+)$/i);

      return match && citedSourceNumbers.has(Number(match[1]));
    });
  }

  renderMarkdown(
    content: string | null | undefined,
    sources?: ChatSource[],
  ): string {
    if (typeof content !== 'string' || !content.trim()) {
      return '';
    }

    // Normalise plural citations into individual citation markers.
    const normalizedContent = content.replace(
      /\[Sources?\s+(\d+(?:\s*,\s*\d+)*)\]/gi,
      (_match, numbers: string) =>
        numbers
          .split(',')
          .map((number) => `[Source ${number.trim()}]`)
          .join(''),
    );
    const sourceByNumber = new Map<number, ChatSource>();

    for (const source of sources ?? []) {
      if (!source || typeof source.source !== 'string') {
        continue;
      }

      const match = source.source.match(/^Source\s+(\d+)$/i);

      if (match) {
        sourceByNumber.set(Number(match[1]), source);
      }
    }

    const citationHtml = new Map<string, string>();
    let citationIndex = 0;

    // Replace citation groups with safe placeholders before Markdown parsing.
    const contentWithPlaceholders = normalizedContent.replace(
      /(?:\s*\[Source\s+\d+\])+/gi,
      (citationGroup) => {
        const sourceNumbers = [
          ...citationGroup.matchAll(/\[Source\s+(\d+)\]/gi),
        ].map((match) => Number(match[1]));

        const groupedSources = new Map<
          string,
          { source: ChatSource; pages: Set<number> }
        >();

        for (const number of sourceNumbers) {
          const source = sourceByNumber.get(number);

          if (!source) {
            continue;
          }

          let group = groupedSources.get(source.document_id);

          if (!group) {
            group = {
              source,
              pages: new Set<number>(),
            };

            groupedSources.set(source.document_id, group);
          }

          if (
            /\.pdf$/i.test(source.file_name) &&
            typeof source.page_number === 'number' &&
            Number.isInteger(source.page_number) &&
            source.page_number > 0
          ) {
            group.pages.add(source.page_number);
          }
        }

        if (!groupedSources.size) {
          return citationGroup;
        }

        const links = [...groupedSources.values()].map(({ source, pages }) => {
          const sortedPages = [...pages].sort((a, b) => a - b);

          const label =
            /\.pdf$/i.test(source.file_name) && sortedPages.length
              ? `${source.file_name} · ${
                  sortedPages.length === 1 ? 'Page' : 'Pages'
                } ${sortedPages.join(', ')}`
              : source.file_name;

          const documentId = encodeURIComponent(source.document_id);

          return `<a href="#rag-document-${documentId}" class="rag-inline-citation" title="Download ${this.escapeHtml(source.file_name)}">${this.escapeHtml(label)}</a>`;
        });

        const placeholder = `RAGCITATIONPLACEHOLDER${citationIndex++}END`;

        citationHtml.set(placeholder, links.join(', '));

        return ` ${placeholder}`;
      },
    );

    // Parse the Markdown first, preserving tables and other formatting.
    let renderedHtml = marked.parse(contentWithPlaceholders, {
      async: false,
      gfm: true,
      breaks: true,
    }) as string;

    // Insert clickable links only after Markdown parsing is complete.
    for (const [placeholder, html] of citationHtml) {
      renderedHtml = renderedHtml.replace(placeholder, html);
    }

    return renderedHtml;
  }
  private escapeHtml(value: string): string {
    const entities: Record<string, string> = {
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    };

    return value.replace(/[&<>"']/g, (character: string): string => {
      return entities[character] ?? character;
    });
  }

  /**
   * Handles clicks on dynamically generated inline citation links.
   */
  @HostListener('click', ['$event'])
  onInlineCitationClick(event: MouseEvent): void {
    const target = event.target;

    if (!(target instanceof Element)) {
      return;
    }

    const citation = target.closest<HTMLAnchorElement>('a.rag-inline-citation');

    if (!citation) {
      return;
    }

    event.preventDefault();

    const href = citation.getAttribute('href') ?? '';
    const prefix = '#rag-document-';

    if (!href.startsWith(prefix)) {
      return;
    }

    let documentId: string;

    try {
      documentId = decodeURIComponent(href.slice(prefix.length));
    } catch {
      return;
    }

    const source = this.chatResponse()?.sources?.find(
      (item) => item.document_id === documentId,
    );

    if (!source) {
      this.chatError.set('Unable to locate the cited document.');
      return;
    }

    this.openSourceDocument(source);
  }
  private readonly currentUser: CurrentUser | null = (() => {
    try {
      const storedUser = sessionStorage.getItem('current_user');
      return storedUser ? (JSON.parse(storedUser) as CurrentUser) : null;
    } catch {
      return null;
    }
  })();

  readonly isAdmin = computed(() => this.currentUser?.role === 'admin');

  readonly selectedProvider = signal<Provider>(
    this.currentUser?.role === 'admin'
      ? 'azure-devops'
      : (this.currentUser?.providers?.[0] ?? 'azure-devops'),
  );

  async selectProvider(provider: Provider): Promise<void> {
    if (!this.isAdmin()) {
      return;
    }

    if (!this.currentUser?.providers?.includes(provider)) {
      return;
    }

    if (this.selectedProvider() === provider) {
      return;
    }

    this.selectedProvider.set(provider);

    console.log('[Workspace] Selected provider:', provider);

    if (provider === 'azure-devops') {
      await this.refreshWorkItems();
    } else if (provider === 'jira') {
      await this.loadJiraProjects();
    }
  }
}
