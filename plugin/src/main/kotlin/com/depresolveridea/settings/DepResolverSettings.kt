package com.depresolveridea.settings

import com.intellij.openapi.application.ApplicationManager
import com.intellij.openapi.components.PersistentStateComponent
import com.intellij.openapi.components.State
import com.intellij.openapi.components.Storage
import com.intellij.openapi.options.Configurable
import com.intellij.openapi.ui.Messages
import java.awt.GridBagConstraints
import java.awt.GridBagLayout
import java.awt.Insets
import java.io.File
import javax.swing.*

@State(
    name = "DepResolverSettings",
    storages = [Storage("dep-resolver.xml")]
)
class DepResolverSettings : PersistentStateComponent<DepResolverSettings.State> {

    data class State(
        var executablePath: String = "dep-resolver",
        var indexUrl: String = "https://pypi.org",
        var extraIndexUrls: String = "",
        var pythonVersion: String = "",
        var includeGroups: String = "",
        var allowPrereleases: Boolean = false,
        var updateInPlace: Boolean = false,
        var noTransitive: Boolean = false,
    )

    private var myState = State()

    override fun getState(): State = myState

    override fun loadState(state: State) {
        myState = state
    }

    companion object {
        fun getInstance(): DepResolverSettings =
            ApplicationManager.getApplication().getService(DepResolverSettings::class.java)
    }
}

class DepResolverConfigurable : Configurable {
    private var panel: JPanel? = null
    private var executableField: JTextField? = null
    private var indexUrlField: JTextField? = null
    private var extraIndexUrlsField: JTextArea? = null
    private var pythonVersionField: JTextField? = null
    private var includeGroupsField: JTextField? = null
    private var prereleasesCheckbox: JCheckBox? = null
    private var updateInPlaceCheckbox: JCheckBox? = null
    private var noTransitiveCheckbox: JCheckBox? = null

    override fun getDisplayName(): String = "Dep Resolver"

    override fun createComponent(): JComponent {
        val p = JPanel(GridBagLayout())
        val gbc = GridBagConstraints().apply {
            fill = GridBagConstraints.HORIZONTAL
            insets = Insets(4, 4, 4, 4)
            anchor = GridBagConstraints.WEST
        }

        var row = 0

        fun addField(label: String, field: JComponent) {
            gbc.gridx = 0; gbc.gridy = row; gbc.weightx = 0.0
            p.add(JLabel(label), gbc)
            gbc.gridx = 1; gbc.weightx = 1.0
            p.add(field, gbc)
            row++
        }

        executableField = JTextField(30)
        addField("Executable path:", executableField!!)

        indexUrlField = JTextField(30)
        addField("Index URL:", indexUrlField!!)

        extraIndexUrlsField = JTextArea(3, 30)
        addField("Extra index URLs (one per line):", JScrollPane(extraIndexUrlsField!!))

        pythonVersionField = JTextField(10)
        addField("Python version:", pythonVersionField!!)

        includeGroupsField = JTextField(20)
        addField("Include groups (comma-separated):", includeGroupsField!!)

        prereleasesCheckbox = JCheckBox("Allow pre-releases")
        gbc.gridx = 1; gbc.gridy = row++; p.add(prereleasesCheckbox!!, gbc)

        updateInPlaceCheckbox = JCheckBox("Update in-place by default")
        gbc.gridy = row++; p.add(updateInPlaceCheckbox!!, gbc)

        noTransitiveCheckbox = JCheckBox("No transitive dependencies")
        gbc.gridy = row++; p.add(noTransitiveCheckbox!!, gbc)

        // Test button
        val testButton = JButton("Test")
        testButton.addActionListener {
            val exec = executableField?.text ?: "dep-resolver"
            try {
                val process = ProcessBuilder(exec, "--version").start()
                val output = process.inputStream.bufferedReader().readText().trim()
                val exitCode = process.waitFor()
                if (exitCode == 0) {
                    Messages.showInfoMessage("dep-resolver found: $output", "Test Successful")
                } else {
                    Messages.showErrorDialog("dep-resolver exited with code $exitCode", "Test Failed")
                }
            } catch (e: Exception) {
                Messages.showErrorDialog("Cannot run dep-resolver: ${e.message}", "Test Failed")
            }
        }
        gbc.gridx = 1; gbc.gridy = row++
        gbc.fill = GridBagConstraints.NONE
        p.add(testButton, gbc)

        // Load current settings
        val state = DepResolverSettings.getInstance().state
        executableField?.text = state.executablePath
        indexUrlField?.text = state.indexUrl
        extraIndexUrlsField?.text = state.extraIndexUrls
        pythonVersionField?.text = state.pythonVersion
        includeGroupsField?.text = state.includeGroups
        prereleasesCheckbox?.isSelected = state.allowPrereleases
        updateInPlaceCheckbox?.isSelected = state.updateInPlace
        noTransitiveCheckbox?.isSelected = state.noTransitive

        panel = p
        return p
    }

    override fun isModified(): Boolean {
        val state = DepResolverSettings.getInstance().state
        return executableField?.text != state.executablePath ||
            indexUrlField?.text != state.indexUrl ||
            extraIndexUrlsField?.text != state.extraIndexUrls ||
            pythonVersionField?.text != state.pythonVersion ||
            includeGroupsField?.text != state.includeGroups ||
            prereleasesCheckbox?.isSelected != state.allowPrereleases ||
            updateInPlaceCheckbox?.isSelected != state.updateInPlace ||
            noTransitiveCheckbox?.isSelected != state.noTransitive
    }

    override fun apply() {
        val state = DepResolverSettings.getInstance().state
        state.executablePath = executableField?.text ?: "dep-resolver"
        state.indexUrl = indexUrlField?.text ?: "https://pypi.org"
        state.extraIndexUrls = extraIndexUrlsField?.text ?: ""
        state.pythonVersion = pythonVersionField?.text ?: ""
        state.includeGroups = includeGroupsField?.text ?: ""
        state.allowPrereleases = prereleasesCheckbox?.isSelected ?: false
        state.updateInPlace = updateInPlaceCheckbox?.isSelected ?: false
        state.noTransitive = noTransitiveCheckbox?.isSelected ?: false
    }
}
