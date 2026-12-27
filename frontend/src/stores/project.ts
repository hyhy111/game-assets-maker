/**
 * Project Store - Manages project state
 */
import { defineStore } from 'pinia';
import { ref, computed, reactive } from 'vue';
import { api } from '@/api';
import type {
  Project,
  CreateProjectData,
  RoleSummary,
  ProjectRenameResult,
  LibraryDeleteResult,
  LegacyMigrationRequest,
  LegacyMigrationResult,
  LegacyProjectImportResult,
} from '@/types';
import { logEvent } from '@/debug/request-log';

export const useProjectStore = defineStore('project', () => {
  // State
  const projects = ref<Project[]>([]);
  const roles = ref<RoleSummary[]>([]);
  const currentProject = ref<Project | null>(null);
  const activeLibraryRole = ref('');
  const libraryViewState = reactive({
    searchQuery: '',
    animationPage: 1,
    scrollY: 0,
    roleScrollTop: 0,
  });
  const loading = ref(false);
  const libraryFailed = ref(false);
  const libraryPath = ref('');
  const error = ref<string | null>(null);

  // Getters
  const hasProject = computed(() => currentProject.value !== null);
  const projectPath = computed(() => currentProject.value?.path);
  const projectId = computed(() => currentProject.value?.id);
  const legacyProjects = computed(() => projects.value.filter(project => project.legacy));
  const isStepCompleted = (step: number) => {
    return currentProject.value?.steps?.[step.toString()]?.completed ?? false;
  };

  // Actions
  async function loadProjects(silent = false) {
    if (!silent) loading.value = true;
    error.value = null;
    try {
      const data = await api.project.getProjects();
      projects.value = data.sort((a, b) => Date.parse(b.modified_at) - Date.parse(a.modified_at));
      libraryFailed.value = false;
      libraryPath.value = '';
      // Build both views from one scan. Older bridges may omit the role on project records.
      const counts = new Map<string, number>();
      for (const { role } of data) {
        if (role) counts.set(role, (counts.get(role) ?? 0) + 1);
      }
      roles.value = Array.from(counts, ([name, projectCount]) => ({ name, projectCount }))
        .sort((a, b) => {
          const left = a.name.toLowerCase();
          const right = b.name.toLowerCase();
          return left < right ? -1 : left > right ? 1 : 0;
        });
      if (data.some(project => !project.role)) {
        try {
          roles.value = await api.project.getRoles();
        } catch (e) {
          logEvent(`Failed to load roles: ${e}`, 'error');
        }
      }
    } catch (e) {
      libraryFailed.value = true;
      error.value = e instanceof Error ? e.message : 'Failed to load projects';
      logEvent(['Failed to load projects:', e].join(' '), 'error');
      const storage = await api.storage.getSettings().catch(() => null);
      libraryPath.value = storage?.success ? storage.settings.projects_root : '';
    } finally {
      if (!silent) loading.value = false;
    }
  }

  async function loadProject(projectId: string) {
    loading.value = true;
    error.value = null;
    try {
      const project = await api.project.getProject(projectId);
      currentProject.value = project;
      return project;
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Failed to load project';
      logEvent(['Failed to load project:', e].join(' '), 'error');
      return null;
    } finally {
      loading.value = false;
    }
  }

  async function createProject(data: CreateProjectData) {
    loading.value = true;
    error.value = null;
    try {
      const project = await api.project.createProject(data);
      projects.value.unshift(project);
      currentProject.value = project;
      return project;
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Failed to create project';
      logEvent(['Failed to create project:', e].join(' '), 'error');
      throw e;
    } finally {
      loading.value = false;
    }
  }

  async function migrateLegacyProjects(migrations: LegacyMigrationRequest[] | string = 'Unknown'): Promise<LegacyMigrationResult> {
    loading.value = true;
    error.value = null;
    try {
      const result = await api.project.migrateLegacyProjects(migrations);
      await loadProjects();
      return result;
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Failed to migrate projects';
      logEvent(['Failed to migrate legacy projects:', e].join(' '), 'error');
      throw e;
    } finally {
      loading.value = false;
    }
  }

  async function importLegacyProjectDirectory(sourceDirectory: string): Promise<LegacyProjectImportResult> {
    loading.value = true;
    error.value = null;
    try {
      const result = await api.project.importLegacyProjectDirectory(sourceDirectory);
      await loadProjects();
      return result;
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Failed to import legacy projects';
      logEvent(['Failed to import legacy projects:', e].join(' '), 'error');
      throw e;
    } finally {
      loading.value = false;
    }
  }

  async function deleteLibraryItem(kind: 'project' | 'role', id: string): Promise<LibraryDeleteResult> {
    let result: LibraryDeleteResult;
    try {
      result = await api.project.deleteLibraryItem(kind, id);
    } catch (e) {
      logEvent(`Failed to delete ${kind}: ${e}`, 'error');
      result = { success: false, code: 'failed', deletedCount: 0 };
    }
    if (!result.success) {
      // A recursive delete can fail after removing some of the files or actions.
      await loadProjects(true);
      return result;
    }
    const matches = (project: Project) => kind === 'role' ? project.role === id : project.id === id;
    const role = kind === 'role' ? id : projects.value.find(matches)?.role;
    projects.value = projects.value.filter(project => !matches(project));
    if (currentProject.value && matches(currentProject.value)) currentProject.value = null;
    const count = projects.value.filter(project => project.role === role).length;
    if (!count) roles.value = roles.value.filter(item => item.name !== role);
    else {
      const summary = roles.value.find(item => item.name === role);
      if (summary) summary.projectCount = count;
    }
    return result;
  }

  async function updateProject(projectId: string, data: Partial<Project>) {
    try {
      const project = await api.project.updateProject(projectId, data);
      const index = projects.value.findIndex(p => p.id === projectId);
      if (index !== -1) {
        projects.value[index] = project;
      }
      if (currentProject.value?.id === projectId) {
        currentProject.value = project;
      }
      return project;
    } catch (e) {
      logEvent(['Failed to update project:', e].join(' '), 'error');
      throw e;
    }
  }

  function applyRename(result: ProjectRenameResult) {
    const replacements = new Map(result.projects.map(project => [project.id, project]));
    const selected = projects.value.find(project => (
      project.role === activeLibraryRole.value && result.idMap[project.id]
    ));
    if (selected) {
      activeLibraryRole.value = replacements.get(result.idMap[selected.id])?.role ?? activeLibraryRole.value;
    }
    if (currentProject.value && result.idMap[currentProject.value.id]) {
      currentProject.value = replacements.get(result.idMap[currentProject.value.id]) ?? null;
    }
    projects.value = projects.value.map(project => replacements.get(result.idMap[project.id]) ?? project);
    roles.value = result.roles;
  }

  function setCurrentProject(project: Project | null) {
    currentProject.value = project;
  }

  function clearError() {
    error.value = null;
  }

  return {
    // State
    projects,
    roles,
    currentProject,
    activeLibraryRole,
    libraryViewState,
    loading,
    libraryFailed,
    libraryPath,
    error,
    // Getters
    hasProject,
    projectPath,
    projectId,
    legacyProjects,
    isStepCompleted,
    // Actions
    loadProjects,
    loadProject,
    createProject,
    migrateLegacyProjects,
    importLegacyProjectDirectory,
    deleteLibraryItem,
    updateProject,
    applyRename,
    setCurrentProject,
    clearError
  };
});
