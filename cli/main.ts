#!/usr/bin/env node

/**
 * HIS收费幽灵对冲检测器 - TypeScript CLI主入口
 *
 * 该文件是TypeScript/Node.js CLI的备用入口点。
 * 主要入口为 dist/index.js（由 TypeScript 编译生成）。
 *
 * 使用方法:
 *   node dist/main.js --input data/sample/charges.csv --verbose
 *   his-ghost --input data/sample/charges.csv --format html
 */

import { Command } from 'commander';
import chalk from 'chalk';
import ora from 'ora';
import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';

const program = new Command();

program
  .name('his-ghost')
  .description('HIS收费幽灵对冲检测器 - 用图异常检测算法识别跨科室收费对冲模式')
  .version('1.0.0')
  .option('-i, --input <path>', '输入收费数据文件（CSV/JSON）', '')
  .option('-o, --output <path>', '输出报告路径', './output/report.html')
  .option('-f, --format <format>', '输出格式: html（默认）、json、csv、all', 'html')
  .option('-t, --threshold <amount>', '对冲金额阈值', '1000')
  .option('--min-amount <amount>', '最小对冲金额', '500')
  .option('--min-cycle-length <length>', '最小环长度', '3')
  .option('--max-length <length>', '最大环长度', '8')
  .option('--min-score <score>', '最小对冲评分', '30')
  .option('--min-ratio <ratio>', '最小对冲比率', '0.3')
  .option('-v, --verbose', '详细输出模式', false)
  .option('--hospital <name>', '医院名称', '某医院')
  .option('--no-llm', '禁用LLM报告', false)
  .option('--python <path>', 'Python解释器路径', 'python')
  .parse(process.argv);

const options = program.opts();

/**
 * 检查Python环境和依赖
 */
async function checkPythonEnvironment(): Promise<boolean> {
  return new Promise((resolve) => {
    const pythonProcess = spawn(options.python, ['-c', 'import sys; print(sys.version)'], {
      stdio: 'pipe',
    });

    pythonProcess.on('close', (code) => {
      resolve(code === 0);
    });

    pythonProcess.on('error', () => {
      resolve(false);
    });
  });
}

/**
 * 获取项目根目录
 */
function getProjectRoot(): string {
  // 尝试多种方式获取项目根目录
  const possiblePaths = [
    path.join(__dirname, '..'),
    path.join(__dirname, '..', '..'),
    process.cwd(),
  ];

  for (const p of possiblePaths) {
    const runPyPath = path.join(p, 'run.py');
    if (fs.existsSync(runPyPath)) {
      return p;
    }
  }

  return process.cwd();
}

/**
 * 运行Python分析
 */
async function runPythonAnalysis(): Promise<void> {
  const spinner = ora('正在启动Python分析引擎...').start();
  const projectRoot = getProjectRoot();

  // 构建Python参数
  const pythonArgs: string[] = [
    path.join(projectRoot, 'run.py'),
    '--input', options.input,
    '--output', options.output,
    '--format', options.format,
    '--threshold', options.threshold,
    '--min-amount', options.minAmount,
    '--min-cycle-length', options.minCycleLength,
    '--max-length', options.maxLength,
    '--min-score', options.minScore,
    '--min-ratio', options.minRatio,
    '--hospital', options.hospital,
  ];

  if (options.verbose) {
    pythonArgs.push('--verbose');
  }

  if (options.noLlm) {
    pythonArgs.push('--no-llm');
  }

  return new Promise((resolve, reject) => {
    const pythonProcess = spawn(options.python, pythonArgs, {
      stdio: options.verbose ? 'inherit' : 'pipe',
      cwd: projectRoot,
    });

    let stderrData = '';

    if (pythonProcess.stderr) {
      pythonProcess.stderr.on('data', (data: Buffer) => {
        stderrData += data.toString();
      });
    }

    pythonProcess.on('close', (code: number) => {
      if (code === 0) {
        spinner.succeed('分析完成');
        resolve();
      } else {
        spinner.fail(`分析失败，退出码: ${code}`);
        if (stderrData && !options.verbose) {
          console.error(chalk.red('[ERROR]'), stderrData);
        }
        reject(new Error(`Python process exited with code ${code}`));
      }
    });

    pythonProcess.on('error', (err: Error) => {
      spinner.fail('启动Python进程失败');
      reject(err);
    });
  });
}

/**
 * 显示帮助信息
 */
function showHelp(): void {
  console.log(`
${chalk.bold('HIS收费幽灵对冲检测器')}

${chalk.cyan('用法:')}
  his-ghost --input <数据文件> [选项]

${chalk.cyan('必选参数:')}
  -i, --input <path>    输入收费数据文件（CSV或JSON格式）

${chalk.cyan('可选参数:')}
  -o, --output <path>   输出报告路径 (默认: ./output/report.html)
  -f, --format <format> 输出格式: html、json、csv、all (默认: html)
  -t, --threshold <n>   对冲金额阈值 (默认: 1000)
  --min-amount <n>       最小对冲金额 (默认: 500)
  --min-cycle-length <n> 最小环长度 (默认: 3)
  --max-length <n>      最大环长度 (默认: 8)
  --min-score <n>       最小对冲评分 (默认: 30)
  --min-ratio <n>       最小对冲比率 (默认: 0.3)
  --hospital <name>     医院名称 (默认: 某医院)
  -v, --verbose        详细输出模式
  --no-llm             禁用LLM报告
  --python <path>       Python解释器路径 (默认: python)

${chalk.cyan('示例:')}
  ${chalk.gray('# 检测收费数据')}
  his-ghost --input data/sample/charges.csv

  ${chalk.gray('# 输出JSON格式')}
  his-ghost --input data/sample/charges.csv --format json --output result.json

  ${chalk.gray('# 详细模式')}
  his-ghost --input data/sample/charges.csv --verbose --min-amount 1000

  ${chalk.gray('# 使用Python3')}
  his-ghost --input data/sample/charges.csv --python python3
`);
}

/**
 * 主函数
 */
async function main(): Promise<void> {
  try {
    // 检查输入文件
    if (!options.input) {
      console.log(chalk.yellow('提示: 请使用 --input 指定收费数据文件'));
      console.log(chalk.blue('快速开始:'));
      console.log(chalk.gray('  his-ghost --input data/sample/charges.csv'));
      console.log('');
      showHelp();
      process.exit(1);
    }

    // 检查输入文件是否存在
    if (!fs.existsSync(options.input)) {
      console.error(chalk.red(`错误: 输入文件不存在: ${options.input}`));
      process.exit(1);
    }

    // 检查Python环境
    const hasPython = await checkPythonEnvironment();
    if (!hasPython) {
      console.error(chalk.red('错误: 未找到Python环境或依赖未安装'));
      console.log(chalk.yellow('请确保已安装Python 3.8+和必要的依赖包:'));
      console.log(chalk.gray('  pip install -r requirements.txt'));
      process.exit(1);
    }

    if (options.verbose) {
      console.log(chalk.blue('='.repeat(60)));
      console.log(chalk.bold('HIS收费幽灵对冲检测器'));
      console.log(chalk.blue('='.repeat(60)));
      console.log(chalk.gray(`输入文件: ${options.input}`));
      console.log(chalk.gray(`输出格式: ${options.format}`));
      console.log(chalk.gray(`输出路径: ${options.output}`));
      console.log(chalk.blue('='.repeat(60)));
      console.log('');
    }

    // 运行分析
    await runPythonAnalysis();

  } catch (error) {
    console.error(chalk.red('错误:'), error instanceof Error ? error.message : String(error));
    process.exit(1);
  }
}

// 导出模块（供其他模块使用）
export { main, runPythonAnalysis, getProjectRoot };

// 直接运行时执行主函数
if (require.main === module) {
  main();
}