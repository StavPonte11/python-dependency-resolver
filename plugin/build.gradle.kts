plugins {
    id("java")
    id("org.jetbrains.kotlin.jvm") version "1.9.25"
    id("org.jetbrains.intellij.platform") version "2.1.0"
}

group = "com.depresolveridea"
version = "1.0.0"

kotlin {
    jvmToolchain(17)
}

repositories {
    mavenCentral()
    intellijPlatform {
        defaultRepositories()
    }
}

intellijPlatform {
    pluginConfiguration {
        id = "com.depresolveridea"
        name = "Dep Resolver"
        version = "1.0.0"
        ideaVersion {
            sinceBuild = "233"
        }
        description = "Resolve Python dependencies from requirements.txt or pyproject.toml"
        vendor {
            name = "dep-resolver contributors"
        }
    }
}

dependencies {
    intellijPlatform {
        create("PC", "2023.3")
        bundledPlugin("com.intellij.modules.python")
    }
    implementation("com.google.code.gson:gson:2.10.1")
}
