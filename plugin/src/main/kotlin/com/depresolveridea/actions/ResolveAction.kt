package com.depresolveridea.actions

import com.google.gson.Gson
import com.google.gson.JsonObject
import com.intellij.notification.NotificationGroupManager
import com.intellij.notification.NotificationType
import com.intellij.openapi.actionSystem.ActionUpdateThread
import com.intellij.openapi.actionSystem.AnAction
import com.intellij.openapi.actionSystem.AnActionEvent
import com.intellij.openapi.actionSystem.CommonDataKeys
import com.intellij.openapi.application.ApplicationManager
import com.intellij.openapi.fileEditor.FileDocumentManager
import com.intellij.openapi.progress.ProgressIndicator
import com.intellij.openapi.progress.Task
import com.intellij.openapi.project.Project
import com.intellij.openapi.ui.DialogWrapper
import com.intellij.openapi.vfs.VirtualFile
import com.intellij.ui.components.JBScrollPane
import com.intellij.util.ui.JBUI
import com.depresolveridea.settings.DepResolverSettings
import java.awt.BorderLayout
import java.awt.Dimension
import javax.swing.*

private val SUPPORTED_FILES = setOf("requirements.txt", "pyproject.toml")
private fun isSupportedFile(file: VirtualFile): Boolean =
    file.name.lowercase() in SUPPORTED_FILES ||
    file.name.lowercase().endsWith("requirements.txt")

// ─── Right-click action on project view / editor ─────────────────────────────

class ResolveAction : AnAction() {

    override fun getActionUpdateThread(): ActionUpdateThread = ActionUpdateThread.BGT

    override fun update(e: AnActionEvent) {
        val file = e.getData(CommonDataKeys.VIRTUAL_FILE)
        e.presentation.isEnabledAndVisible = file != null && isSupportedFile(file)
    }

    override fun actionPerformed(e: AnActionEvent) {
        val project = e.project ?: return
        val file = e.getData(CommonDataKeys.VIRTUAL_FILE) ?: return
        triggerResolve(project, file)
    }
}

// ─── Tools menu action (active editor file) ──────────────────────────────────

class ResolveActiveFileAction : AnAction() {

    override fun getActionUpdateThread(): ActionUpdateThread = ActionUpdateThread.BGT

    override fun update(e: AnActionEvent) {
        val file = e.getData(CommonDataKeys.VIRTUAL_FILE)
        e.presentation.isEnabled = file != null && isSupportedFile(file)
    }

    override fun actionPerformed(e: AnActionEvent) {
        val project = e.project ?: return
        val file = e.getData(CommonDataKeys.VIRTUAL_FILE) ?: return
        triggerResolve(project, file)
    }
}

// ─── Core resolution trigger ─────────────────────────────────────────────────

fun triggerResolve(project: Project, file: VirtualFile) {
    // Save open documents before resolving
    ApplicationManager.getApplication().invokeAndWait {
        FileDocumentManager.getInstance().saveAllDocuments()
    }

    object : Task.Backgroundable(project, "Resolving dependencies…", true) {
        override fun run(indicator: ProgressIndicator) {
            indicator.isIndeterminate = true
            indicator.text = "Running dep-resolver on ${file.name}…"

            val result = runResolver(file.path, project)

            ApplicationManager.getApplication().invokeLater {
                handleResult(project, file, result)
            }
        }
    }.queue()
}

// ─── Execute dep-resolver subprocess ─────────────────────────────────────────

data class ResolverOutput(
    val exitCode: Int,
    val stdout: String,
    val stderr: String,
)

fun runResolver(filePath: String, project: Project): ResolverOutput {
    val settings = DepResolverSettings.getInstance().state

    val cmd = mutableListOf(
        settings.resolverExecutable,
        "resolve",
        filePath,
        "--format", "json",
    )

    if (settings.indexUrl.isNotBlank() && settings.indexUrl != "https://pypi.org") {
        cmd += listOf("--index-url", settings.indexUrl)
    }
    settings.extraIndexUrls.trim().split(" ").filter { it.isNotBlank() }.forEach { url ->
        cmd += listOf("--extra-index-url", url)
    }
    if (settings.pythonVersion.isNotBlank()) {
        cmd += listOf("--python", settings.pythonVersion)
    }
    if (settings.allowPrereleases) {
        cmd += "--pre"
    }
    if (settings.updateInplace && filePath.endsWith("pyproject.toml")) {
        cmd += "--update-inplace"
    }
    settings.includeGroups.trim().split(",").filter { it.isNotBlank() }.forEach { group ->
        cmd += listOf("--include-group", group.trim())
    }

    return try {
        val process = ProcessBuilder(cmd)
            .directory(java.io.File(filePath).parentFile)
            .redirectErrorStream(false)
            .start()

        val stdout = process.inputStream.bufferedReader().readText()
        val stderr = process.errorStream.bufferedReader().readText()
        val exitCode = process.waitFor()

        ResolverOutput(exitCode, stdout, stderr)
    } catch (e: Exception) {
        ResolverOutput(-1, "", "Failed to run dep-resolver: ${e.message}\n\nIs it installed? Run: pip install dep-resolver")
    }
}

// ─── Handle result ────────────────────────────────────────────────────────────

fun handleResult(project: Project, file: VirtualFile, output: ResolverOutput) {
    val settings = DepResolverSettings.getInstance().state

    if (output.exitCode != 0) {
        notifyError(project, "Resolution failed (exit ${output.exitCode}): ${output.stderr}")
        return
    }

    if (output.stdout.isBlank()) {
        notifyError(project, "dep-resolver produced no output. Check the executable path in Settings > Tools > Dep Resolver.")
        return
    }

    // Parse JSON output
    val gson = Gson()
    val result = try {
        gson.fromJson(output.stdout, JsonObject::class.java)
    } catch (e: Exception) {
        notifyError(project, "Could not parse resolver output: ${e.message}")
        return
    }

    val meta = result.getAsJsonObject("meta")
    val success = meta?.get("success")?.asBoolean ?: false
    val conflicts = result.getAsJsonArray("conflicts")
    val resolved = result.getAsJsonArray("resolved")
    val warnings = result.getAsJsonArray("warnings")

    if (!success || (conflicts != null && conflicts.size() > 0)) {
        val conflictMessages = conflicts?.joinToString("\n") { elem ->
            elem.asJsonObject.get("message")?.asString ?: elem.toString()
        } ?: "Unknown conflict"
        showConflictDialog(project, conflictMessages)
        return
    }

    if (settings.showDiffAfterResolve) {
        showResolutionDialog(project, file, resolved, warnings)
    } else {
        val count = resolved?.size() ?: 0
        notifyInfo(project, "✅ Resolved $count packages for ${file.name}")
    }

    // Refresh file in IDE if updated in-place
    file.refresh(true, false)
}

// ─── Dialogs ─────────────────────────────────────────────────────────────────

fun showResolutionDialog(
    project: Project,
    file: VirtualFile,
    resolved: com.google.gson.JsonArray?,
    warnings: com.google.gson.JsonArray?,
) {
    val sb = StringBuilder()
    sb.appendLine("Resolved packages for ${file.name}")
    sb.appendLine("=".repeat(50))
    sb.appendLine()

    val direct = resolved?.filter {
        it.asJsonObject.get("is_direct")?.asBoolean == true
    } ?: emptyList()
    val transitive = resolved?.filter {
        it.asJsonObject.get("is_direct")?.asBoolean == false
    } ?: emptyList()

    if (direct.isNotEmpty()) {
        sb.appendLine("Direct dependencies (${direct.size}):")
        direct.forEach { pkg ->
            val obj = pkg.asJsonObject
            val name = obj.get("name")?.asString ?: ""
            val version = obj.get("version")?.asString ?: ""
            val extras = obj.getAsJsonArray("extras")?.joinToString(",") { it.asString } ?: ""
            val extrasStr = if (extras.isNotEmpty()) "[$extras]" else ""
            sb.appendLine("  $name$extrasStr == $version")
        }
    }

    if (transitive.isNotEmpty()) {
        sb.appendLine()
        sb.appendLine("Transitive dependencies (${transitive.size}):")
        transitive.forEach { pkg ->
            val obj = pkg.asJsonObject
            sb.appendLine("  ${obj.get("name")?.asString} == ${obj.get("version")?.asString}")
        }
    }

    if (warnings != null && warnings.size() > 0) {
        sb.appendLine()
        sb.appendLine("Warnings:")
        warnings.forEach { w -> sb.appendLine("  ⚠ ${w.asString}") }
    }

    ResolutionResultDialog(project, sb.toString(), file).show()
}

fun showConflictDialog(project: Project, message: String) {
    ApplicationManager.getApplication().invokeLater {
        JOptionPane.showMessageDialog(
            null,
            "Dependency conflicts detected:\n\n$message",
            "Dep Resolver — Conflicts",
            JOptionPane.ERROR_MESSAGE,
        )
    }
}

fun notifyInfo(project: Project, message: String) {
    NotificationGroupManager.getInstance()
        .getNotificationGroup("DepResolver")
        .createNotification(message, NotificationType.INFORMATION)
        .notify(project)
}

fun notifyError(project: Project, message: String) {
    NotificationGroupManager.getInstance()
        .getNotificationGroup("DepResolver")
        .createNotification(message, NotificationType.ERROR)
        .notify(project)
}

// ─── Resolution result dialog ─────────────────────────────────────────────────

class ResolutionResultDialog(
    project: Project,
    private val content: String,
    private val file: VirtualFile,
) : DialogWrapper(project) {

    init {
        title = "Dep Resolver — Results for ${file.name}"
        init()
    }

    override fun createCenterPanel(): JComponent {
        val textArea = JTextArea(content).apply {
            isEditable = false
            font = java.awt.Font("Monospaced", java.awt.Font.PLAIN, 12)
            background = UIManager.getColor("Panel.background")
        }
        val scrollPane = JBScrollPane(textArea).apply {
            preferredSize = Dimension(700, 450)
        }
        return JPanel(BorderLayout()).apply {
            border = JBUI.Borders.empty(8)
            add(scrollPane, BorderLayout.CENTER)
        }
    }

    override fun createActions(): Array<Action> {
        return arrayOf(okAction)
    }
}
