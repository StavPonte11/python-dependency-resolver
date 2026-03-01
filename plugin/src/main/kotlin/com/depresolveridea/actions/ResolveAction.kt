package com.depresolveridea.actions

import com.depresolveridea.settings.DepResolverSettings
import com.google.gson.Gson
import com.google.gson.JsonObject
import com.intellij.notification.NotificationGroupManager
import com.intellij.notification.NotificationType
import com.intellij.openapi.actionSystem.AnAction
import com.intellij.openapi.actionSystem.AnActionEvent
import com.intellij.openapi.actionSystem.CommonDataKeys
import com.intellij.openapi.progress.ProgressIndicator
import com.intellij.openapi.progress.ProgressManager
import com.intellij.openapi.progress.Task
import com.intellij.openapi.ui.DialogWrapper
import com.intellij.openapi.vfs.VirtualFileManager
import com.intellij.ui.components.JBScrollPane
import java.awt.BorderLayout
import java.awt.Dimension
import java.awt.Font
import javax.swing.JComponent
import javax.swing.JPanel
import javax.swing.JTextArea

class ResolveAction : AnAction("Resolve Dependencies", "Resolve Python dependencies", null) {

    override fun update(e: AnActionEvent) {
        val file = e.getData(CommonDataKeys.VIRTUAL_FILE)
        val visible = file != null && (
            file.name == "requirements.txt" ||
            file.name.endsWith("requirements.txt") ||
            file.name == "pyproject.toml"
        )
        e.presentation.isEnabledAndVisible = visible
    }

    override fun actionPerformed(e: AnActionEvent) {
        val project = e.project ?: return
        val file = e.getData(CommonDataKeys.VIRTUAL_FILE) ?: return
        val settings = DepResolverSettings.getInstance()
        val state = settings.state

        val executable = state.executablePath.ifEmpty { "dep-resolver" }

        val args = mutableListOf("resolve", file.path, "--format", "json")
        if (state.pythonVersion.isNotEmpty()) {
            args.addAll(listOf("--python", state.pythonVersion))
        }
        if (state.indexUrl.isNotEmpty() && state.indexUrl != "https://pypi.org") {
            args.addAll(listOf("--index-url", state.indexUrl))
        }
        for (url in state.extraIndexUrls.split("\n").filter { it.isNotBlank() }) {
            args.addAll(listOf("--extra-index-url", url.trim()))
        }
        for (group in state.includeGroups.split(",").filter { it.isNotBlank() }) {
            args.addAll(listOf("--include-group", group.trim()))
        }
        if (state.allowPrereleases) args.add("--pre")
        if (state.noTransitive) args.add("--no-transitive")
        if (state.updateInPlace) args.add("--update-inplace")

        ProgressManager.getInstance().run(object : Task.Backgroundable(
            project, "Resolving dependencies...", true
        ) {
            override fun run(indicator: ProgressIndicator) {
                indicator.text = "Running dep-resolver..."
                indicator.isIndeterminate = true

                try {
                    val processBuilder = ProcessBuilder(listOf(executable) + args)
                    processBuilder.redirectErrorStream(false)
                    val process = processBuilder.start()
                    val stdout = process.inputStream.bufferedReader().readText()
                    val stderr = process.errorStream.bufferedReader().readText()
                    val exitCode = process.waitFor()

                    when (exitCode) {
                        0 -> {
                            // Show diff view
                            val diffArgs = mutableListOf("resolve", file.path, "--format", "diff")
                            val diffProcess = ProcessBuilder(listOf(executable) + diffArgs).start()
                            val diffOutput = diffProcess.inputStream.bufferedReader().readText()
                            diffProcess.waitFor()

                            com.intellij.openapi.application.ApplicationManager.getApplication().invokeLater {
                                ResultDialog(diffOutput.ifEmpty { stdout }).show()
                                if (state.updateInPlace) {
                                    VirtualFileManager.getInstance().asyncRefresh(null)
                                }
                            }
                        }
                        2 -> {
                            // Conflicts
                            com.intellij.openapi.application.ApplicationManager.getApplication().invokeLater {
                                try {
                                    val json = Gson().fromJson(stdout, JsonObject::class.java)
                                    val conflicts = json.getAsJsonArray("conflicts")
                                    val msg = conflicts?.joinToString("\n") {
                                        it.asJsonObject.get("message")?.asString ?: ""
                                    } ?: "Unknown conflict"
                                    ResultDialog("Conflicts detected:\n\n$msg").show()
                                } catch (ex: Exception) {
                                    ResultDialog("Conflicts detected:\n\n$stdout\n$stderr").show()
                                }
                            }
                        }
                        else -> {
                            com.intellij.openapi.application.ApplicationManager.getApplication().invokeLater {
                                NotificationGroupManager.getInstance()
                                    .getNotificationGroup("DepResolver")
                                    .createNotification(
                                        "dep-resolver error (exit code $exitCode): $stderr",
                                        NotificationType.ERROR
                                    )
                                    .notify(project)
                            }
                        }
                    }
                } catch (ex: Exception) {
                    com.intellij.openapi.application.ApplicationManager.getApplication().invokeLater {
                        NotificationGroupManager.getInstance()
                            .getNotificationGroup("DepResolver")
                            .createNotification(
                                "Failed to run dep-resolver: ${ex.message}",
                                NotificationType.ERROR
                            )
                            .notify(project)
                    }
                }
            }
        })
    }

    private class ResultDialog(private val content: String) : DialogWrapper(true) {
        init {
            title = "Dependency Resolution Result"
            init()
        }

        override fun createCenterPanel(): JComponent {
            val panel = JPanel(BorderLayout())
            val textArea = JTextArea(content)
            textArea.isEditable = false
            textArea.font = Font(Font.MONOSPACED, Font.PLAIN, 13)
            val scrollPane = JBScrollPane(textArea)
            scrollPane.preferredSize = Dimension(700, 500)
            panel.add(scrollPane, BorderLayout.CENTER)
            return panel
        }
    }
}
