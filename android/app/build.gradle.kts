plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.mango.mycalendar"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.mango.mycalendar"  // 예전 앱과 같아야 덮어 깔린다
        minSdk = 26
        targetSdk = 36
        versionCode = 11
        versionName = "1.0.6"
    }

    // 서명 키는 저장소에 두지 않는다. 빌드할 때 환경 변수로 넘긴다.
    signingConfigs {
        create("release") {
            System.getenv("TOMATO_KEYSTORE")?.let {
                storeFile = file(it)
                storePassword = System.getenv("TOMATO_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("TOMATO_KEY_ALIAS")
                keyPassword = System.getenv("TOMATO_KEYSTORE_PASSWORD")
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
            if (System.getenv("TOMATO_KEYSTORE") != null) signingConfig = signingConfigs.getByName("release")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures { compose = true; buildConfig = true }
}

kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }

dependencies {
    val bom = platform("androidx.compose:compose-bom:2025.12.00")
    implementation(bom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-core")
    implementation("androidx.activity:activity-compose:1.11.0")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.9.4")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
    implementation("androidx.glance:glance-appwidget:1.1.1")  // 홈 화면 위젯
    implementation("androidx.work:work-runtime-ktx:2.10.5")    // 앱을 안 열어도 위젯용으로 동기화

    // 시험: 휴대폰 없이 이 컴퓨터에서 저장소·동기화를 돌려본다 (PC 앱과 같은 결과가 나오는지)
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.xerial:sqlite-jdbc:3.50.3.0")
    testImplementation("org.json:json:20250517")
}
