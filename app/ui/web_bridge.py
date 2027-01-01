from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot


class OlegWebBridge(QObject):
    """Narrow, explicit Qt WebChannel bridge between HTML UI and Python core."""

    stateUpdated = Signal(str)
    messageAdded = Signal(str, str)
    historyUpdated = Signal(str)
    modelsUpdated = Signal(str)
    pageChanged = Signal(str)
    voiceStateChanged = Signal(str, str)
    voiceTranscriptChanged = Signal(str)
    financeDraftChanged = Signal(str)
    draftTextChanged = Signal(str)
    audioLevelChanged = Signal(float)
    busyChanged = Signal(bool)
    connectionChanged = Signal(str)
    toastRequested = Signal(str, str)
    speechPlaybackChanged = Signal(bool)
    sidebarToggleRequested = Signal()
    searchRequested = Signal()
    developerStateChanged = Signal(str)

    def __init__(self, main_window: Any) -> None:
        super().__init__()
        self.main_window = main_window

    @Slot(result=str)
    def getInitialState(self) -> str:
        return self.main_window.export_ui_state()

    @Slot()
    def refreshState(self) -> None:
        self.stateUpdated.emit(self.main_window.export_ui_state())

    @Slot(result=str)
    def startMobileGateway(self) -> str:
        try:
            return self.main_window.start_mobile_gateway()
        except Exception as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)

    @Slot()
    def stopMobileGateway(self) -> None:
        self.main_window.stop_mobile_gateway()

    @Slot(result=str)
    def getMobileDevices(self) -> str:
        return self.main_window.list_mobile_devices()

    @Slot(str, result=str)
    def revokeMobileDevice(self, device_id: str) -> str:
        return self.main_window.revoke_mobile_device(str(device_id or ""))

    @Slot(str)
    def sendMessage(self, text: str) -> None:
        self.main_window.send_message(str(text or "").strip())

    @Slot()
    def newChat(self) -> None:
        self.main_window.new_chat()

    @Slot(str)
    def switchConversation(self, conversation_id: str) -> None:
        self.main_window.load_conversation(str(conversation_id or ""))

    @Slot(str)
    def navigateTo(self, page_id: str) -> None:
        self.main_window.navigate_page(str(page_id or "chat"))

    @Slot()
    def startFigmaExport(self) -> None:
        self.main_window.start_figma_export_from_ui()

    @Slot(str)
    def setModel(self, model_name: str) -> None:
        self.main_window.set_model(str(model_name or ""))

    @Slot()
    def installOllama(self) -> None:
        self.main_window.start_first_run_setup("install_ollama")

    @Slot()
    def downloadSelectedModel(self) -> None:
        self.main_window.start_first_run_setup("download_model")

    @Slot()
    def recheckDependencies(self) -> None:
        self.main_window.recheck_first_run_setup()

    @Slot()
    def refreshModels(self) -> None:
        self.main_window.refresh_models()

    @Slot()
    def startFinanceVoiceEntry(self) -> None:
        self.main_window.start_finance_voice_entry()

    @Slot()
    def openVoiceMode(self) -> None:
        self.main_window.open_voice_mode()

    @Slot()
    def closeVoiceMode(self) -> None:
        self.main_window.close_voice_mode()

    @Slot()
    def toggleVoiceRecording(self) -> None:
        self.main_window.toggle_voice_recording()

    @Slot(str)
    def setVoiceModel(self, model_name: str) -> None:
        self.main_window.set_voice_model(str(model_name or "gigaam"))

    @Slot()
    def toggleSpeechOutput(self) -> None:
        self.main_window.toggle_speech_output()

    @Slot()
    def stopSpeech(self) -> None:
        self.main_window.stop_speech()

    @Slot()
    def toggleSidebar(self) -> None:
        self.sidebarToggleRequested.emit()

    @Slot()
    def focusSearch(self) -> None:
        self.searchRequested.emit()

    @Slot(str)
    def queueAgentPlan(self, task_id: str) -> None:
        self.main_window.queue_agent_plan_from_ui(str(task_id or ""))

    @Slot(str)
    def cancelAgentPlan(self, task_id: str) -> None:
        self.main_window.cancel_agent_plan_from_ui(str(task_id or ""))

    @Slot(str, str, str)
    def startContinuousSession(self, title: str, goal: str, priority: str) -> None:
        self.main_window.start_continuous_session_from_ui(title, goal, priority)

    @Slot(str)
    def pauseContinuousSession(self, session_id: str) -> None:
        self.main_window.pause_continuous_session_from_ui(str(session_id or ""))

    @Slot(str)
    def resumeContinuousSession(self, session_id: str) -> None:
        self.main_window.resume_continuous_session_from_ui(str(session_id or ""))

    @Slot(str)
    def cancelContinuousSession(self, session_id: str) -> None:
        self.main_window.cancel_continuous_session_from_ui(str(session_id or ""))

    @Slot(str)
    def startAgentTask(self, task_id: str) -> None:
        try:
            self.main_window.task_engine.start_agent_task(str(task_id or ""))
            self.main_window._refresh_workspace_data()
        except Exception as exc:
            self.toastRequested.emit("Не удалось запустить задачу", str(exc))

    @Slot(str)
    def completeAgentTask(self, task_id: str) -> None:
        self.main_window.complete_agent_task_from_ui(str(task_id or ""))

    @Slot(str, str, str)
    def createAgentTask(self, title: str, description: str, priority: str) -> None:
        self.main_window.create_agent_task_from_ui(title, description, priority)

    @Slot(str, str, str, str)
    def editAgentTask(self, task_id: str, title: str, description: str, priority: str) -> None:
        self.main_window.edit_agent_task_from_ui(task_id, title, description, priority)

    @Slot(str)
    def deleteAgentTask(self, task_id: str) -> None:
        self.main_window.delete_agent_task_from_ui(task_id)

    @Slot(str, str)
    def createReminder(self, title: str, due_at: str) -> None:
        self.main_window.create_reminder_from_ui(title, due_at)

    @Slot(str, str, str)
    def editReminder(self, task_id: str, title: str, due_at: str) -> None:
        self.main_window.edit_reminder_from_ui(task_id, title, due_at)

    @Slot(str)
    def deleteReminder(self, task_id: str) -> None:
        self.main_window.delete_reminder_from_ui(task_id)

    @Slot(str, str, str, str, str)
    def createFinanceTransaction(self, kind: str, amount: str, category: str, description: str, occurred_at: str) -> None:
        self.main_window.create_finance_transaction_from_ui(kind, amount, category, description, occurred_at)

    @Slot()
    def exportFinanceXlsx(self) -> None:
        self.main_window.export_finance_xlsx_from_ui()

    @Slot()
    def syncFinanceGoogleSheets(self) -> None:
        self.main_window.sync_finance_google_sheets_from_ui()

    @Slot(str)
    def deleteFinanceTransaction(self, transaction_id: str) -> None:
        self.main_window.delete_finance_transaction_from_ui(transaction_id)

    def createMemory(self, title: str, content: str, category: str, tags: str, source: str = "manual_ui") -> None:
        self.main_window.create_memory_from_ui(title, content, category, tags)

    @Slot(str, str, str, str, str)
    def editMemory(self, memory_id: str, title: str, content: str, category: str, tags: str) -> None:
        self.main_window.edit_memory_from_ui(memory_id, title, content, category, tags)

    @Slot(str)
    def deleteMemory(self, memory_id: str) -> None:
        self.main_window.delete_memory_from_ui(memory_id)

    @Slot(str, str, str)
    def createKnowledgeNode(self, node_type: str, title: str, description: str) -> None:
        self.main_window.create_knowledge_node_from_ui(node_type, title, description)

    @Slot(str, str, str, str)
    def createKnowledgeEdge(self, source_id: str, target_id: str, relation_type: str, description: str) -> None:
        self.main_window.create_knowledge_edge_from_ui(source_id, target_id, relation_type, description)

    @Slot(str)
    def deleteKnowledgeNode(self, node_id: str) -> None:
        self.main_window.delete_knowledge_node_from_ui(node_id)

    @Slot(str)
    def deleteKnowledgeEdge(self, edge_id: str) -> None:
        self.main_window.delete_knowledge_edge_from_ui(edge_id)

    @Slot()
    def refreshKnowledgeGraph(self) -> None:
        self.main_window.refresh_knowledge_graph_from_ui()

    @Slot()
    def findKnowledgeLinks(self) -> None:
        self.main_window.find_knowledge_links_from_ui()

    @Slot()
    def findSemanticKnowledgeLinks(self) -> None:
        self.main_window.find_semantic_knowledge_links_from_ui()

    @Slot(str, bool)
    def reviewKnowledgeSuggestion(self, suggestion_id: str, accept: bool) -> None:
        self.main_window.review_knowledge_suggestion_from_ui(suggestion_id, accept)

    @Slot(str, str)
    def resolveKnowledgeConflict(self, conflict_id: str, resolution: str) -> None:
        self.main_window.resolve_knowledge_conflict_from_ui(str(conflict_id or ""), str(resolution or ""))

    @Slot(str, str, str, str)
    def saveCatalogItem(self, catalog: str, item_id: str, title: str, description: str) -> None:
        self.main_window.save_catalog_item(catalog, item_id, title, description)

    @Slot(str, str)
    def deleteCatalogItem(self, catalog: str, item_id: str) -> None:
        self.main_window.delete_catalog_item(catalog, item_id)

    @Slot(str)
    def installSkill(self, manifest_json: str) -> None:
        self.main_window.install_skill_from_ui(str(manifest_json or ""))

    @Slot(str)
    def runSkill(self, name: str) -> None:
        self.main_window.run_skill_from_ui(str(name or ""))

    @Slot(str, str)
    def updateSkill(self, name: str, manifest_json: str) -> None:
        self.main_window.update_skill_from_ui(str(name or ""), str(manifest_json or ""))

    @Slot(str)
    def uninstallSkill(self, name: str) -> None:
        self.main_window.uninstall_skill_from_ui(str(name or ""))

    @Slot(str)
    def installPlugin(self, manifest_json: str) -> None:
        self.main_window.install_plugin_from_ui(str(manifest_json or ""))

    @Slot(str, str)
    def updatePlugin(self, name: str, manifest_json: str) -> None:
        self.main_window.update_plugin_from_ui(str(name or ""), str(manifest_json or ""))

    @Slot(str, bool)
    def setExtensionEnabled(self, name: str, enabled: bool) -> None:
        self.main_window.set_extension_enabled_from_ui(str(name or ""), bool(enabled))

    @Slot(str)
    def uninstallPlugin(self, name: str) -> None:
        self.main_window.uninstall_plugin_from_ui(str(name or ""))

    @Slot()
    def refreshExtensions(self) -> None:
        self.main_window.refresh_extensions_from_ui()

    @Slot()
    def chooseDeveloperWorkspace(self) -> None:
        self.main_window.choose_developer_workspace()

    @Slot(str)
    def setDeveloperWorkspace(self, path: str) -> None:
        self.main_window.set_developer_workspace(str(path or ""))

    @Slot()
    def refreshDeveloperWorkspace(self) -> None:
        self.main_window.refresh_developer_workspace()

    @Slot(str)
    def runDeveloperTask(self, task: str) -> None:
        self.main_window.run_developer_task(str(task or ""))

    @Slot(bool)
    def approveDeveloperAction(self, approved: bool) -> None:
        self.main_window.approve_developer_action(bool(approved))

    @Slot(str, bool)
    def resolveToolApproval(self, approval_id: str, approved: bool) -> None:
        self.main_window.resolve_tool_approval_from_ui(str(approval_id or ""), bool(approved))

    @Slot(str, str, str, str)
    def requestToolRecovery(
        self, operation_id: str, tool_name: str, resolution: str, evidence_note: str,
    ) -> None:
        self.main_window.request_tool_recovery_from_ui(
            str(operation_id or ""), str(tool_name or ""),
            str(resolution or ""), str(evidence_note or ""),
        )

    @Slot()
    def refreshDeveloperGit(self) -> None:
        self.main_window.refresh_developer_git()

    @Slot()
    def runDeveloperTests(self) -> None:
        self.main_window.run_developer_tests()

    @Slot(str)
    def runDeveloperCommand(self, command_id: str) -> None:
        self.main_window.run_developer_command(str(command_id or ""))

    @Slot(result=str)
    def getBackupState(self) -> str:
        return self.main_window.get_backup_state_from_ui()

    @Slot()
    def createBackup(self) -> None:
        self.main_window.create_backup_from_ui()

    @Slot(str)
    def verifyBackup(self, backup_path: str) -> None:
        self.main_window.verify_backup_from_ui(str(backup_path or ""))

    @Slot(str)
    def restoreBackup(self, backup_path: str) -> None:
        self.main_window.restore_backup_from_ui(str(backup_path or ""))

    @Slot(bool, int, int)
    def setBackupSchedule(self, enabled: bool, interval_hours: int, retention_count: int) -> None:
        self.main_window.set_backup_schedule_from_ui(bool(enabled), int(interval_hours), int(retention_count))

    @Slot(str)
    def showToast(self, title: str, message: str) -> None:
        # HTML may request only a presentation toast; no privileged action is exposed.
        self.toastRequested.emit(str(title or "Олег"), str(message or ""))
