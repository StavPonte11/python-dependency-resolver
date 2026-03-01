plugins {
    id("java")
    id("org.jetbrains.kotlin.jvm") version "1.9.25"
    id("org.jetbrains.intellij.platform") version "2.1.0"
}

group = "com.depresolveridea"
version = "1.0.0"

repositories {
    mavenCentral()
    intellijPlatform {
        defaultRepositories()
    }
}

intellijPlatform {
    pluginConfiguration {
        id = "com.depresolveridea.depresolveridea"
        name = "Dep Resolver"
        version = "1.0.0"
        description = """
            Resolves Python dependencies to the most advanced compatible versions.
            Right-click any requirements.txt or pyproject.toml to resolve dependencies.
        """.trimIndent()
        changeNotes = "Initial release."
        ideaVersion {
            sinceBuild = "233"   // PyCharm 2023.3+
        }
    }
    signing {
        // Set via environment variables for CI:
        // CERTIFICATE_CHAIN, PRIVATE_KEY, PRIVATE_KEY_PASSWORD
        certificateChainFile = file("certs/chain.crt").takeIf { it.exists() }
        privateKeyFile = file("certs/private.pem").takeIf { it.exists() }
        password = System.getenv("PRIVATE_KEY_PASSWORD") ?: ""
    }
    publishing {
        token = System.getenv("PUBLISH_TOKEN") ?: ""
    }
}

dependencies {
    intellijPlatform {
        // Target PyCharm Professional (or Community)
        pycharmprofessional("2024.1")
        // For Community: pycharmcommunity("2024.1")
        instrumentationTools()
    }
    implementation("com.google.code.gson:gson:2.10.1")
}

kotlin {
    jvmToolchain(17)
}
