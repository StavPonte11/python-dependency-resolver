package com.depresolveridea.settings

import com.intellij.openapi.application.ApplicationManager
import com.intellij.openapi.components.PersistentStateComponent
import com.intellij.openapi.components.State
import com.intellij.openapi.components.Storage
import com.intellij.openapi.options.Configurable
import com.intellij.ui.components.JBCheckBox
import com.intellij.ui.components.JBTextField
import com.intellij.util.ui.FormBuilder
import javax.swing.JComponent
import javax.swing.JPanel

// ─── Persistent state ────────────────────────────────────────────────────────

data class DepResolverState(
    var resolverExecutable: String = "dep-resolver",
    var indexUrl: String = "https://pypi.org",
    var extraIndexUrls: String = "",          // newline-separated
    var pythonVersion: String = "",           // blank = auto-detect
    var allowPrereleases: Boolean = false,
    var updateInplace: Boolean = false,
    var includeGroups: String = "",           // comma-separated
    var showDiffAfterResolve: Boolean = true,
    var autoResolveOnSave: Boolean = false,
)

@State(
    name = "DepResolverSettings",
    storages = [Storage("DepResolverSettings.xml")]
)
class DepResolverSettings : PersistentStateComponent<DepResolverState> {
    private var state = DepResolverState()

    override fun getState(): DepResolverState = state

    override fun loadState(state: DepResolverState) {
        this.state = state
    }

    companion object {
        fun getInstance(): DepResolverSettings =
            ApplicationManager.getApplication().getService(DepResolverSettings::class.java)
    }
}

// ─── Settings UI (Configurable) ──────────────────────────────────────────────

class DepResolverConfigurable : Configurable {

    private lateinit var executableField: JBTextField
    private lateinit var indexUrlField: JBTextField
    private lateinit var extraIndexUrlsField: JBTextField
    private lateinit var pythonVersionField: JBTextField
    private lateinit var allowPrereleasesBox: JBCheckBox
    private lateinit var updateInplaceBox: JBCheckBox
    private lateinit var includeGroupsField: JBTextField
    private lateinit var showDiffBox: JBCheckBox
    private lateinit var autoResolveBox: JBCheckBox

    override fun getDisplayName(): String = "Dep Resolver"

    override fun createComponent(): JComponent {
        executableField = JBTextField()
        indexUrlField = JBTextField()
        extraIndexUrlsField = JBTextField()
        pythonVersionField = JBTextField()
        allowPrereleasesBox = JBCheckBox("Allow pre-release versions")
        updateInplaceBox = JBCheckBox("Update pyproject.toml in-place after resolution")
        includeGroupsField = JBTextField()
        showDiffBox = JBCheckBox("Show diff panel after resolution")
        autoResolveBox = JBCheckBox("Auto-resolve on file save (⚠ slow)")

        return FormBuilder.createFormBuilder()
            .addLabeledComponent("Resolver executable:", executableField)
            .addTooltip("Path to the dep-resolver executable, e.g. dep-resolver or /usr/local/bin/dep-resolver")
            .addSeparator()
            .addLabeledComponent("Primary index URL:", indexUrlField)
            .addTooltip("PyPI or private Artifactory/devpi URL")
            .addLabeledComponent("Extra index URLs:", extraIndexUrlsField)
            .addTooltip("Additional index URLs, space-separated")
            .addSeparator()
            .addLabeledComponent("Target Python version:", pythonVersionField)
            .addTooltip("e.g. 3.11. Leave blank to use the project's interpreter.")
            .addLabeledComponent("Include groups:", includeGroupsField)
            .addTooltip("Poetry groups or optional-dep groups, comma-separated e.g. dev,test")
            .addSeparator()
            .addComponent(allowPrereleasesBox)
            .addComponent(updateInplaceBox)
            .addComponent(showDiffBox)
            .addComponent(autoResolveBox)
            .addComponentFillVertically(JPanel(), 0)
            .panel
    }

    override fun isModified(): Boolean {
        val s = DepResolverSettings.getInstance().state
        return executableField.text != s.resolverExecutable ||
               indexUrlField.text != s.indexUrl ||
               extraIndexUrlsField.text != s.extraIndexUrls ||
               pythonVersionField.text != s.pythonVersion ||
               allowPrereleasesBox.isSelected != s.allowPrereleases ||
               updateInplaceBox.isSelected != s.updateInplace ||
               includeGroupsField.text != s.includeGroups ||
               showDiffBox.isSelected != s.showDiffAfterResolve ||
               autoResolveBox.isSelected != s.autoResolveOnSave
    }

    override fun apply() {
        val s = DepResolverSettings.getInstance().state
        s.resolverExecutable = executableField.text.trim()
        s.indexUrl = indexUrlField.text.trim()
        s.extraIndexUrls = extraIndexUrlsField.text.trim()
        s.pythonVersion = pythonVersionField.text.trim()
        s.allowPrereleases = allowPrereleasesBox.isSelected
        s.updateInplace = updateInplaceBox.isSelected
        s.includeGroups = includeGroupsField.text.trim()
        s.showDiffAfterResolve = showDiffBox.isSelected
        s.autoResolveOnSave = autoResolveBox.isSelected
    }

    override fun reset() {
        val s = DepResolverSettings.getInstance().state
        executableField.text = s.resolverExecutable
        indexUrlField.text = s.indexUrl
        extraIndexUrlsField.text = s.extraIndexUrls
        pythonVersionField.text = s.pythonVersion
        allowPrereleasesBox.isSelected = s.allowPrereleases
        updateInplaceBox.isSelected = s.updateInplace
        includeGroupsField.text = s.includeGroups
        showDiffBox.isSelected = s.showDiffAfterResolve
        autoResolveBox.isSelected = s.autoResolveOnSave
    }
}
