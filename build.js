const fs = require('fs');
const path = require('path');
const JavaScriptObfuscator = require('javascript-obfuscator');
const CleanCSS = require('clean-css');

const jsDir = path.join(__dirname, 'app', 'static', 'js');
const cssDir = path.join(__dirname, 'app', 'static', 'css');
const distJsDir = path.join(__dirname, 'app', 'static', 'dist', 'js');
const distCssDir = path.join(__dirname, 'app', 'static', 'dist', 'css');

// Ensure dist directories exist
[distJsDir, distCssDir].forEach(dir => {
    if (!fs.existsSync(dir)) {
        fs.mkdirSync(dir, { recursive: true });
    }
});

// Process JS files
const jsFiles = fs.readdirSync(jsDir).filter(f => f.endsWith('.js'));
jsFiles.forEach(file => {
    const filePath = path.join(jsDir, file);
    const content = fs.readFileSync(filePath, 'utf-8');
    // Don't obfuscate already minified files
    if (file.includes('.min.')) {
        fs.writeFileSync(path.join(distJsDir, file), content);
        return;
    }
    const obfuscationResult = JavaScriptObfuscator.obfuscate(content, {
        compact: true,
        controlFlowFlattening: true,
        controlFlowFlatteningThreshold: 0.75,
        deadCodeInjection: true,
        deadCodeInjectionThreshold: 0.4,
        debugProtection: true,
        debugProtectionInterval: 2000,
        disableConsoleOutput: true,
        identifierNamesGenerator: 'hexadecimal',
        log: false,
        numbersToExpressions: true,
        renameGlobals: false,
        selfDefending: true,
        simplify: true,
        splitStrings: true,
        splitStringsChunkLength: 10,
        stringArray: true,
        stringArrayCallsTransform: true,
        stringArrayCallsTransformThreshold: 0.5,
        stringArrayEncoding: ['base64'],
        stringArrayIndexShift: true,
        stringArrayRotate: true,
        stringArrayShuffle: true,
        stringArrayWrappersCount: 1,
        stringArrayWrappersChainedCalls: true,
        stringArrayWrappersParametersMaxCount: 2,
        stringArrayWrappersType: 'variable',
        stringArrayThreshold: 0.75,
        unicodeEscapeSequence: false
    });
    fs.writeFileSync(path.join(distJsDir, file), obfuscationResult.getObfuscatedCode());
    console.log(`Obfuscated JS: ${file}`);
});

// Process CSS files
const cssFiles = fs.readdirSync(cssDir).filter(f => f.endsWith('.css'));
cssFiles.forEach(file => {
    const filePath = path.join(cssDir, file);
    const content = fs.readFileSync(filePath, 'utf-8');
    if (file.includes('.min.')) {
        fs.writeFileSync(path.join(distCssDir, file), content);
        return;
    }
    const output = new CleanCSS({}).minify(content);
    fs.writeFileSync(path.join(distCssDir, file), output.styles);
    console.log(`Minified CSS: ${file}`);
});
